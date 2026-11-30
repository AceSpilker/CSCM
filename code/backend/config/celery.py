"""Celery 应用（docs/backend.html）：队列 heavy / io / default，Beat 计划存 MySQL。"""
import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("cscm")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()


# ---- 定时计划连续失败自动暂停（docs/modules.html 定时任务规则：连续 3 次失败自动暂停并告警）----
from celery.signals import task_failure, task_success  # noqa: E402

SCHED_FAIL_LIMIT = 3


def _periodic_names() -> set:
    """当前已登记的 Beat 计划目标函数集合（用于判断失败的任务是否来自定时计划）。"""
    try:
        from django_celery_beat.models import PeriodicTask

        return set(PeriodicTask.objects.filter(enabled=True).values_list("task", flat=True))
    except Exception:  # noqa: BLE001
        return set()


@task_failure.connect
def _on_task_failure(sender=None, exception=None, **kwargs):
    """定时计划任务失败：Redis 计数，连续 3 次 → 暂停该计划 + SCHEDULE_PAUSED 告警。"""
    name = sender.name if sender is not None else None
    if not name or name not in _periodic_names():
        return
    try:
        from django.core.cache import cache
        from django_celery_beat.models import PeriodicTask
        from django.utils import timezone

        from apps.cscm.services.alerts import raise_alert

        key = f"cscm:sched:fail:{name}"
        try:
            fails = cache.incr(key)
        except ValueError:
            cache.set(key, 1, timeout=7 * 86400)
            fails = 1
        if fails >= SCHED_FAIL_LIMIT:
            now = timezone.now()
            for p in PeriodicTask.objects.filter(task=name, enabled=True):
                p.enabled, p.last_run_at = False, now
                p.save(update_fields=["enabled", "last_run_at"])
                raise_alert("SCHEDULE_PAUSED", "schedule", p.id, "WARN", f"定时计划「{p.name}」已自动暂停",
                            f"目标函数 {name} 连续失败 {fails} 次，已自动暂停；请排查后在定时任务页重新启用。最近错误：{str(exception)[:300]}")
            cache.delete(key)
    except Exception:  # noqa: BLE001 信号处理器不得影响任务本身
        pass


@task_success.connect
def _on_task_success(sender=None, **kwargs):
    name = sender.name if sender is not None else None
    if name and name in _periodic_names():
        try:
            from django.core.cache import cache

            cache.delete(f"cscm:sched:fail:{name}")
        except Exception:  # noqa: BLE001
            pass
