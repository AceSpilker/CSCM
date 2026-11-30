"""自动化管理接口（docs/api.html 任务 / modules 定时任务）：自动续期配置 + Beat 定时任务。"""
from django_celery_beat.models import CrontabSchedule, PeriodicTask
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.common.exceptions import BizError
from apps.common.models import fill_audit_user
from apps.common.permissions import RbacPermission
from apps.common.response import ok, lt
from apps.system.models import Config

# 续期页展示的参数分组（database-ops.html 参数表）
RENEWAL_KEYS = [
    ("renew", "续期策略", [
        ("cert.renew.enabled", "全局自动续期"),
    ]),
    ("retry", "失败重试", [
        ("cert.renew.max_retry", "最大自动重试"),
        ("cert.renew.backoff_minutes", "退避策略（分钟）"),
        ("cert.renew.fail_alert_threshold", "连续失败告警阈值"),
    ]),
    ("deploy", "Deploy Hook", [
        ("cert.deploy.auto_rollback", "检查失败自动回滚"),
        ("cert.deploy.hook_path", "Hook 脚本路径"),
        ("cert.deploy.max_concurrent", "并发部署任务上限"),
        ("cert.deploy.per_server", "单服务器并发上限"),
    ]),
]


class RenewalViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {"list": "monitor:task:manage", "save": "monitor:task:manage"}

    def list(self, request):
        configs = {c.key: c for c in Config.objects.filter(key__startswith="cert.renew") |
                   Config.objects.filter(key__startswith="cert.deploy")}
        groups = []
        for key, title, items in RENEWAL_KEYS:
            fields = []
            for cfg_key, label in items:
                c = configs.get(cfg_key)
                fields.append({"key": cfg_key, "label": label, "value": c.value if c else "",
                               "configId": c.id if c else None})
            groups.append({"group": key, "title": title, "fields": fields})
        # 续期检查计划（cron）只读展示：来自 Beat 计划，修改请到定时任务页
        cron = PeriodicTask.objects.filter(task="cscm.tasks.certbot.renew_all").first()
        return Response(ok({"groups": groups,
                            "schedule": {"cron": f"{cron.crontab.minute} {cron.crontab.hour} * * *",
                                         "enabled": cron.enabled} if cron else None}))

    @action(detail=False, methods=["post"])
    def save(self, request):
        """保存续期配置（批量；改动经操作日志中间件留痕；敏感项由前端二次确认）。"""
        updates = request.data or []
        if not isinstance(updates, list):
            raise BizError(422, "SYS.PARAM_INVALID", "body 应为 [{configId, value}] 数组")
        changed = []
        for item in updates:
            c = Config.objects.filter(id=item.get("configId")).first()
            if not c:
                continue
            c.value = str(item.get("value", ""))
            fill_audit_user(c, request.user.id)
            c.save(update_fields=["value", "update_by", "update_time"])
            changed.append(c.key)
        return Response(ok({"changed": changed}))


BUILTIN_SCHEDULES = {"certbot 续期检查", "证书到期扫描", "服务器连接检测", "HTTPS 健康检查", "证书有效性检测",
                     "DNS 解析检测", "离线补偿部署", "保留期清理", "任务补偿重投"}
CRON_FIELDS = ("minute", "hour", "day_of_month", "month_of_year", "day_of_week")


def _cron_text(cr) -> str:
    return f"{cr.minute} {cr.hour} {cr.day_of_month} {cr.month_of_year} {cr.day_of_week}"


class ScheduleViewSet(viewsets.ViewSet):
    """Beat 定时任务管理（docs/modules.html 定时任务：启停 / 立即执行 / 新增自定义计划）。"""

    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {"list": "monitor:task:manage", "toggle": "monitor:task:manage", "run": "monitor:task:manage",
                        "run_by_task": "monitor:task:manage", "create": "monitor:task:manage", "destroy": "monitor:task:manage"}

    def list(self, request):
        data = []
        for t in PeriodicTask.objects.exclude(task__startswith="celery.").order_by("id"):
            cr = t.crontab
            if cr is None:                    # interval / solar 调度不在 CSCM 计划内，跳过
                continue
            data.append({
                "id": t.id, "name": t.name, "task": t.task, "enabled": t.enabled,
                "cron": _cron_text(cr), "cronFields": {f: getattr(cr, f) for f in CRON_FIELDS},
                "timezone": str(cr.timezone),
                "description": t.description or "",
                "lastRunAt": lt(t.last_run_at).strftime("%Y-%m-%d %H:%M") if t.last_run_at else None,
                "totalRunCount": t.total_run_count,
                "queue": queue_of(t.task),
                "builtin": t.name in BUILTIN_SCHEDULES,
            })
        return Response(ok(data))

    def create(self, request):
        """新增自定义计划：任务名须为已注册的 cscm.tasks.* 任务；Cron 五段。"""
        body = request.data or {}
        name = (body.get("name") or "").strip()
        task = (body.get("task") or "").strip()
        cron = (body.get("cron") or "").split()
        if not name or not task or len(cron) != 5:
            raise BizError(422, "SYS.PARAM_INVALID", "名称、任务与 Cron（五段）必填")
        if not task.startswith("cscm.tasks."):
            raise BizError(422, "SYS.PARAM_INVALID", "任务名须以 cscm.tasks. 开头")
        if PeriodicTask.objects.filter(name=name).exists():
            raise BizError(1001, "SYS.DUPLICATE", "计划名称已存在")
        try:
            cr, _ = CrontabSchedule.objects.get_or_create(
                minute=cron[0], hour=cron[1], day_of_week=cron[4], day_of_month=cron[2],
                month_of_year=cron[3], timezone="Asia/Shanghai")
        except Exception as exc:  # noqa: BLE001
            raise BizError(422, "SYS.PARAM_INVALID", f"Cron 表达式非法：{exc}")
        t = PeriodicTask.objects.create(name=name, task=task, crontab=cr, enabled=True,
                                        description=body.get("description", ""))
        return Response(ok({"id": t.id, "name": t.name, "cron": _cron_text(cr)}))

    def destroy(self, request, pk=None):
        t = PeriodicTask.objects.filter(id=pk).first()
        if not t:
            raise BizError(404, "SYS.NOT_FOUND", "定时任务不存在")
        if t.name in BUILTIN_SCHEDULES:
            raise BizError(403, "SCHEDULE.BUILTIN", "内置计划不可删除，可使用「停用」")
        t.delete()
        return Response(ok(None))

    @action(detail=True, methods=["post"])
    def toggle(self, request, pk=None):
        t = PeriodicTask.objects.filter(id=pk).first()
        if not t:
            raise BizError(404, "SYS.NOT_FOUND", "定时任务不存在")
        t.enabled = not t.enabled
        t.save()
        return Response(ok({"id": t.id, "enabled": t.enabled}))

    @action(detail=False, methods=["post"], url_path="run_by_task")
    def run_by_task(self, request):
        """按任务名立即执行（续期配置页「立即执行续期检查」等入口）。"""
        from celery import current_app

        task_name = (request.data or {}).get("task") or ""
        t = PeriodicTask.objects.filter(task=task_name).first()
        if not t or t.task.startswith("celery."):
            raise BizError(404, "SYS.NOT_FOUND", "定时任务不存在")
        queue = queue_of(t.task)
        result = current_app.send_task(t.task, queue=queue)
        return Response(ok({"dispatched": t.task, "celeryId": result.id, "queue": queue, "schedule": t.name}, "TASK.ACCEPTED"), status=202)

    @action(detail=True, methods=["post"])
    def run(self, request, pk=None):
        """立即执行：按任务类型投递到对应队列，并创建 ssl_task 记录（CSCM 业务任务）。"""
        t = PeriodicTask.objects.filter(id=pk).first()
        if not t:
            raise BizError(404, "SYS.NOT_FOUND", "定时任务不存在")
        from celery import current_app

        queue = queue_of(t.task)
        result = current_app.send_task(t.task, queue=queue)
        return Response(ok({"dispatched": t.task, "celeryId": result.id, "queue": queue},
                           "TASK.ACCEPTED"), status=202)


def queue_of(task_name: str) -> str:
    """CSCM 业务任务按 backend.html 队列分工；框架维护任务走 default。"""
    from apps.cscm.tasks.framework import TASK_TYPES

    mapping = {
        "renew_all": "heavy", "scan_expiry": "default", "check_all": "io",
        "check_https": "io", "verify_all": "io", "check_dns": "io",
        "compensate": "io", "clean_retention": "default", "reconcile": "default",
    }
    last = task_name.rsplit(".", 1)[-1].lower()
    return mapping.get(last, "default")
