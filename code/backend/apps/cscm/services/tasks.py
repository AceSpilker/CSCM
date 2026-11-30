"""任务用例（docs/api.html 任务 · docs/workflows 任务状态机）：人工重试 / 取消 / 关联任务的取消。

状态机约束：
- 人工重试：仅 FAILED / CANCELLED（否则 3002）；新建一条 PENDING 任务继承原参数并记录 retry_of_id，retry_count 从 0 计数，原任务保留。
- 取消：仅 PENDING / QUEUED / RETRYING；RUNNING 返回 3003（部署类任务中途终止有风险，不做强杀）。
"""
from celery import current_app
from django.db.models import Q
from django.utils import timezone

from apps.cscm.errors import TASK_ALREADY_RUNNING, TASK_NOT_CANCELLABLE, TASK_NOT_RETRYABLE, err
from apps.cscm.models import SslTask
from apps.cscm.tasks.framework import append_log, submit

ACTIVE = ("PENDING", "QUEUED", "RUNNING", "RETRYING")
MANUAL_RETRYABLE = ("FAILED", "CANCELLED")
CANCELLABLE = ("PENDING", "QUEUED", "RETRYING")
FINAL = ("SUCCESS", "FAILED", "SKIPPED", "CANCELLED")


def _active_dup(task: SslTask) -> SslTask | None:
    """同类型 + 同关联对象 存在活动任务（docs：并发与幂等）。"""
    cond = Q()
    for field in ("certificate_id", "server_id", "domain_id", "deployment_id"):
        value = getattr(task, field)
        if value:
            cond |= Q(**{field: value})
    qs = SslTask.objects.filter(task_type=task.task_type, task_status__in=ACTIVE)
    if cond:
        qs = qs.filter(cond)
    else:
        qs = qs.filter(certificate_id__isnull=True, server_id__isnull=True, domain_id__isnull=True, deployment_id__isnull=True)
    return qs.order_by("-id").first()


def retry_task(task: SslTask, user=None) -> SslTask:
    """人工重试：新建任务继承原参数，原任务保持不变。"""
    if task.task_status not in MANUAL_RETRYABLE:
        raise err(*TASK_NOT_RETRYABLE, message="仅失败 / 已取消的任务可重试")
    dup = _active_dup(task)
    if dup:
        raise err(*TASK_ALREADY_RUNNING, data={"task_id": dup.id, "task_no": dup.task_no})
    operator = getattr(user, "username", "system") if user else "system"
    new = submit(task.task_type, task.task_name, params=dict(task.params or {}), trigger="retry", user=user,
                 certificate_id=task.certificate_id, server_id=task.server_id, domain_id=task.domain_id,
                 deployment_id=task.deployment_id)
    new.retry_of_id = task.id
    new.save(update_fields=["retry_of_id", "update_time"])
    append_log(task.id, f"人工重试（{operator}）→ 新任务 {new.task_no}", level="WARN")
    append_log(new.id, f"由任务 {task.task_no} 人工重试创建，参数已继承", level="INFO")
    return new


def cancel_task(task: SslTask, user=None) -> SslTask:
    """人工取消：未开始执行的 任务置 CANCELLED；RUNNING / 终态返回 3003。"""
    if task.task_status in FINAL or task.task_status == "RUNNING":
        raise err(*TASK_NOT_CANCELLABLE,
                  message="任务已开始执行，不能取消" if task.task_status == "RUNNING" else "任务已进入终态，不能取消")
    if task.celery_task_id:
        try:
            current_app.control.revoke(task.celery_task_id, terminate=False)
        except Exception:  # noqa: BLE001 broker 不可用时仍以数据库状态为准：Worker 领取时 _load 会拒绝 CANCELLED
            pass
    task.task_status = "CANCELLED"
    task.end_time = timezone.now()
    task.next_retry_at = None
    task.save(update_fields=["task_status", "end_time", "next_retry_at", "update_time"])
    append_log(task.id, f"任务取消（{getattr(user, 'username', 'system') if user else 'system'}）", level="WARN")
    return task


def cancel_related(*, certificate_id=None, server_id=None, domain_id=None, user=None) -> int:
    """取消某对象全部未执行的任务（归档证书 / 删除对象时使用）；RUNNING 任务继续执行完（docs/modules.html 禁用规则）。"""
    qs = SslTask.objects.filter(task_status__in=CANCELLABLE)
    if certificate_id is not None:
        qs = qs.filter(certificate_id=certificate_id)
    if server_id is not None:
        qs = qs.filter(server_id=server_id)
    if domain_id is not None:
        qs = qs.filter(domain_id=domain_id)
    n = 0
    for t in list(qs):
        cancel_task(t, user)
        n += 1
    return n
