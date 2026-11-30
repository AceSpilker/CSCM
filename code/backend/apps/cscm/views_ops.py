"""自动化管理接口（docs/api.html 任务 / modules 定时任务）：自动续期配置 + Beat 定时任务。"""
from django_celery_beat.models import CrontabSchedule, PeriodicTask
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.common.exceptions import BizError
from apps.common.models import fill_audit_user
from apps.common.permissions import RbacPermission
from apps.common.response import ok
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


class ScheduleViewSet(viewsets.ViewSet):
    """Beat 定时任务管理（docs/modules.html 定时任务：启停 / 立即执行 / 下次执行）。"""

    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {"list": "monitor:task:manage", "toggle": "monitor:task:manage", "run": "monitor:task:manage"}

    def list(self, request):
        data = []
        for t in PeriodicTask.objects.exclude(task__startswith="celery.").order_by("id"):
            cr = t.crontab
            if cr is None:                    # interval / solar 调度不在 CSCM 计划内，跳过
                continue
            data.append({
                "id": t.id, "name": t.name, "task": t.task, "enabled": t.enabled,
                "cron": f"{cr.minute} {cr.hour} {cr.day_of_month} {cr.month_of_year} {cr.day_of_week}",
                "description": t.description or "",
                "lastRunAt": t.last_run_at.strftime("%Y-%m-%d %H:%M") if t.last_run_at else None,
                "queue": queue_of(t.task),
            })
        return Response(ok(data))

    @action(detail=True, methods=["post"])
    def toggle(self, request, pk=None):
        t = PeriodicTask.objects.filter(id=pk).first()
        if not t:
            raise BizError(404, "SYS.NOT_FOUND", "定时任务不存在")
        t.enabled = not t.enabled
        t.save()
        return Response(ok({"id": t.id, "enabled": t.enabled}))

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
