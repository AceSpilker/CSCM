"""任务框架（docs/backend.html 任务提交与去重 · workflows）：ssl_task 唯一真相源。

submit()：预检并发任务（3001）→ 事务内建 ssl_task(PENDING) → 投递 Celery → 回写 celery_task_id。
任务执行器（cscm/tasks/jobs.py）在 before/after 钩子里回写状态、步骤与日志。
"""
import json
import logging

from celery import current_app
from django.db import transaction
from django.utils import timezone

from apps.common.response import lt


from apps.cscm.errors import REDIS_UNAVAILABLE, TASK_ALREADY_RUNNING, err
from apps.cscm.models import SslTask, TaskLog

logger = logging.getLogger("apps.cscm.task")

# 任务类型 → 展示名 / 队列 / 软硬超时 / 最大重试（docs/backend.html 任务清单）
TASK_TYPES = {
    "SERVER_CHECK": ("服务器连接检测", "io", 120, 300, 1),
    "NGINX_CHECK": ("Nginx 状态检测", "io", 120, 300, 1),
    "DNS_CHECK": ("DNS 解析检测", "io", 180, 300, 1),
    "CERT_ISSUE": ("证书申请", "heavy", 600, 900, 3),
    "CERT_RENEW": ("证书续期", "heavy", 900, 1200, 0),
    "CERT_DEPLOY": ("证书部署", "heavy", 300, 600, 3),
    "CERT_ROLLBACK": ("证书回滚", "heavy", 300, 600, 0),
    "CERT_VERIFY": ("证书有效性检测", "io", 120, 300, 1),
    "HTTPS_CHECK": ("HTTPS 健康检查", "io", 300, 600, 0),
    "NOTIFICATION": ("通知发送", "io", 60, 120, 3),
}


def next_task_no() -> str:
    from django.utils import timezone as tz

    today = tz.localdate().strftime("%Y%m%d")
    with transaction.atomic():
        seq = SslTask.all_objects.select_for_update().filter(task_no__startswith=f"T-{today}-").count()
        return f"T-{today}-{seq + 1:04d}"


def submit(task_type: str, name: str, *, params: dict | None = None, trigger: str = "manual",
           user=None, certificate_id=None, server_id=None, domain_id=None, deployment_id=None,
           dedupe_keys: tuple | None = None):
    """提交异步任务；dedupe_keys 里任一对象在活动状态时返回 3001。"""
    display, queue, soft, hard, max_retry = TASK_TYPES[task_type]
    active = ("PENDING", "QUEUED", "RUNNING", "RETRYING")
    qs = SslTask.objects.filter(task_type=task_type, task_status__in=active)
    if dedupe_keys:
        from django.db.models import Q

        cond = Q()
        for field, value in dedupe_keys:
            if value is not None:
                cond |= Q(**{field: value})
        if cond:
            qs = qs.filter(cond)
    running = qs.order_by("-id").first()
    if running:
        raise err(*TASK_ALREADY_RUNNING, data={"task_id": running.id, "task_no": running.task_no})

    # broker 连通性检查（共享 Redis 可能被 allkeys-lru 逐出 / 重启）
    try:
        conn = current_app.connection()
        conn.ensure_connection(max_retries=1)
    except Exception as e:  # noqa: BLE001
        logger.error("celery broker unavailable: %s", e)
        raise err(*REDIS_UNAVAILABLE)

    with transaction.atomic():
        task = SslTask(
            task_no=next_task_no(), task_type=task_type, task_name=name, queue=queue,
            task_status="PENDING", trigger_type=trigger, params=params or {},
            max_retry=max_retry,
            certificate_id=certificate_id, server_id=server_id, domain_id=domain_id,
            deployment_id=deployment_id,
            triggered_by_id=getattr(user, "id", None),
            triggered_by_name=getattr(user, "nickname", None) or getattr(user, "username", "") or "系统",
        )
        task.save()
        result = current_app.send_task(
            f"cscm.tasks.jobs.{task_type.lower()}",
            args=[task.id], queue=queue, soft_time_limit=soft, time_limit=hard)
        task.celery_task_id = result.id
        task.task_status = "QUEUED"
        task.save(update_fields=["celery_task_id", "task_status", "update_time"])
    logger.info("task submitted %s %s queue=%s", task.task_no, task_type, queue)
    return task


def task_payload(t: SslTask, with_steps: bool = False, with_logs_after: int = -1, with_names: bool = False) -> dict:
    data = {
        "id": t.id, "taskNo": t.task_no, "taskType": t.task_type, "taskName": t.task_name,
        "taskStatus": t.task_status, "queue": t.queue, "triggerType": t.trigger_type,
        "triggeredByName": t.triggered_by_name, "retryCount": t.retry_count, "maxRetry": t.max_retry,
        "progress": t.progress, "currentStep": t.current_step,
        "startTime": lt(t.start_time).strftime("%Y-%m-%d %H:%M:%S") if t.start_time else None,
        "endTime": lt(t.end_time).strftime("%Y-%m-%d %H:%M:%S") if t.end_time else None,
        "durationMs": t.duration_ms, "resultSummary": t.result_summary,
        "errorCode": t.error_code or None, "errorMessage": t.error_message or None,
        "certificateId": t.certificate_id, "serverId": t.server_id, "domainId": t.domain_id,
        "deploymentId": t.deployment_id,
        "createTime": lt(t.create_time).strftime("%Y-%m-%d %H:%M:%S"),
    }
    if with_names:  # 详情页展示关联对象名称
        from apps.cscm.models import Certificate, Domain, Server

        c = Certificate.all_objects.filter(id=t.certificate_id).first() if t.certificate_id else None
        sv = Server.all_objects.filter(id=t.server_id).first() if t.server_id else None
        dm = Domain.objects.filter(id=t.domain_id).first() if t.domain_id else None
        data.update({"certificateName": c.certificate_name if c else None, "serverName": sv.server_name if sv else None,
                     "domainName": dm.domain_name if dm else None})
    if with_steps:
        from apps.cscm.models import DeploymentStep  # 步骤展示复用部署步骤模型（阶段 3 接入）
        data["steps"] = []
    if with_logs_after is not None:
        logs = TaskLog.objects.filter(task_id=t.id, seq__gt=with_logs_after).order_by("seq")
        data["logs"] = [{
            "seq": l.seq, "level": l.level, "step": l.step, "message": l.message,
            "logTime": lt(l.log_time).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
        } for l in logs]
    return data


def append_log(task_id: int, message: str, level: str = "INFO", step: str = ""):
    """追加任务日志（终态前先写 Redis 供前端轮询，落库由终态钩子批量执行；阶段 1 简化为直接落库）。"""
    seq = TaskLog.objects.filter(task_id=task_id).count() + 1
    TaskLog.objects.create(task_id=task_id, seq=seq, level=level, step=step,
                           message=message[:8000], log_time=timezone.now())
