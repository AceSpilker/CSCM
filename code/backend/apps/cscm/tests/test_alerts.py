"""告警生命周期测试（docs/workflows 告警生命周期 · docs/backend.html 并发控制：告警去重与静默）。"""
from django.utils import timezone

from apps.cscm.services.alerts import raise_alert, resolve_alerts
from apps.cscm.models import Alert


def test_dedupe_increments_and_silences(db, celery_stub, server):
    a = raise_alert("SSH_FAILED", "server", server.id, "CRITICAL", "节点失联", "无法连接")
    assert a.status == "OPEN" and a.repeat_count == 1 and a.silenced_until is not None
    b = raise_alert("SSH_FAILED", "server", server.id, "CRITICAL", "节点失联", "无法连接")
    assert b.id == a.id and b.repeat_count == 2
    # 静默窗口内重复出现：累加次数但不再推送（NOTIFICATION 任务只在首次创建）
    notify_calls = [c for c in celery_stub.send_task.call_args_list if "notification" in str(c)]
    assert len(notify_calls) == 1
    # 窗口过后再次推送
    a.silenced_until = timezone.now() - timezone.timedelta(minutes=1)
    a.save()
    raise_alert("SSH_FAILED", "server", server.id, "CRITICAL", "节点失联", "无法连接")
    notify_calls = [c for c in celery_stub.send_task.call_args_list if "notification" in str(c)]
    assert len(notify_calls) == 2


def test_acknowledged_not_repushed(db, celery_stub, server):
    a = raise_alert("HTTPS_FAILED", "server", server.id, "WARN", "x", "y")
    Alert.objects.filter(id=a.id).update(status="ACKNOWLEDGED", silenced_until=None)
    raise_alert("HTTPS_FAILED", "server", server.id, "WARN", "x", "y")
    notify_calls = [c for c in celery_stub.send_task.call_args_list if "notification" in str(c)]
    assert len(notify_calls) == 1


def test_resolve_sends_recovery_once(db, celery_stub, server):
    raise_alert("SSH_FAILED", "server", server.id, "CRITICAL", "节点失联", "无法连接")
    n = resolve_alerts("SSH_FAILED", "server", server.id)
    assert n == 1
    a = Alert.objects.get(dedupe_key=f"SSH_FAILED:server:{server.id}")
    assert a.status == "RESOLVED" and a.resolved_at is not None
    from apps.cscm.models import SslTask

    recovery = SslTask.objects.filter(task_type="NOTIFICATION", params__subject__startswith="[恢复]")
    assert recovery.count() == 1
    assert resolve_alerts("SSH_FAILED", "server", server.id) == 0


def test_hostkey_error_marks_server_and_alerts(db, celery_stub, server):
    from apps.cscm.services.alerts import mark_server_hostkey_error

    mark_server_hostkey_error(server, "登记 A，实际 B")
    s = type(server).objects.get(id=server.id)
    assert s.status == "ERROR" and "Host Key" in s.error_message
    assert Alert.objects.filter(alert_type="HOST_KEY_MISMATCH", object_id=server.id, level="CRITICAL").exists()
