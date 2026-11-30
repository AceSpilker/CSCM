"""任务框架与用例测试（docs/workflows 任务状态机 · docs/api.html 任务 3001/3002/3003）。"""
import pytest

from apps.common.exceptions import BizError
from apps.cscm.tasks.framework import next_task_no, submit
from apps.cscm.tasks.jobs import _load as claim
from apps.cscm.services.tasks import cancel_task, retry_task


def test_submit_dedupes_active(db, celery_stub, server):
    from apps.cscm.models import SslTask

    t = submit("SERVER_CHECK", "检测", trigger="manual", server_id=server.id, dedupe_keys=(("server_id", server.id),))
    assert t.task_status == "QUEUED" and t.task_no.startswith("T-")
    assert celery_stub.send_task.call_args.kwargs["queue"] == "io"
    with pytest.raises(BizError) as e:
        submit("SERVER_CHECK", "检测", trigger="manual", server_id=server.id, dedupe_keys=(("server_id", server.id),))
    assert e.value.code == 3001 and e.value.data["task_id"] == t.id
    # 终态后不再去重
    SslTask.objects.filter(id=t.id).update(task_status="SUCCESS")
    assert submit("SERVER_CHECK", "检测", trigger="manual", server_id=server.id, dedupe_keys=(("server_id", server.id),))


def test_submit_rejects_invalid_trigger(db, celery_stub):
    with pytest.raises(ValueError):
        submit("SERVER_CHECK", "x", trigger="schedule")


def test_submit_params_redacted(db, celery_stub):
    t = submit("NOTIFICATION", "n", params={"webhook": "https://x/y?key=abc", "password": "p"}, trigger="system")
    assert t.params["webhook"] == "***" and t.params["password"] == "***"


def test_task_no_increments_from_max(db, celery_stub):
    from apps.cscm.models import SslTask

    today = next_task_no()[:12]
    SslTask.objects.create(task_no=f"{today}0041", task_type="NOTIFICATION", task_name="x", queue="io",
                           task_status="SUCCESS", max_retry=0, progress=0, create_time=__import__("django.utils.timezone", fromlist=["now"]).now(), update_time=__import__("django.utils.timezone", fromlist=["now"]).now())
    assert next_task_no().endswith("0042")


def test_claim_is_atomic_and_idempotent(db, celery_stub):
    t = submit("DNS_CHECK", "d", trigger="manual")
    assert claim(t.id) is not None and t.__class__.objects.get(id=t.id).task_status == "RUNNING"
    assert claim(t.id) is None                   # 重复投递 / reconcile 重投：已被领取，不重复执行
    t2 = submit("DNS_CHECK", "d2", trigger="manual", domain_id=7)     # 不同对象的任务互不阻塞
    from apps.cscm.models import SslTask

    SslTask.objects.filter(id=t2.id).update(task_status="CANCELLED")
    assert claim(t2.id) is None                   # 已取消的任务不会被领取


def test_retry_creates_new_task_and_keeps_original(db, celery_stub, server):
    from apps.cscm.models import SslTask

    t = submit("SERVER_CHECK", "检测", trigger="manual", server_id=server.id, dedupe_keys=(("server_id", server.id),))
    SslTask.objects.filter(id=t.id).update(task_status="FAILED", retry_count=3, error_message="boom")
    new = retry_task(SslTask.objects.get(id=t.id), None)
    assert new.id != t.id and new.retry_of_id == t.id and new.retry_count == 0 and new.trigger_type == "retry"
    assert new.server_id == server.id and new.task_status == "QUEUED"
    assert SslTask.objects.get(id=t.id).task_status == "FAILED"      # 原任务保留


def test_retry_rules(db, celery_stub):
    from apps.cscm.models import SslTask

    t = submit("DNS_CHECK", "d", trigger="manual", domain_id=9)
    SslTask.objects.filter(id=t.id).update(task_status="SUCCESS")
    with pytest.raises(BizError) as e:
        retry_task(SslTask.objects.get(id=t.id), None)
    assert e.value.code == 3002


def test_cancel_rules(db, celery_stub):
    from apps.cscm.models import SslTask

    t = submit("DNS_CHECK", "d", trigger="manual", domain_id=1)
    cancel_task(SslTask.objects.get(id=t.id))
    assert SslTask.objects.get(id=t.id).task_status == "CANCELLED"
    t2 = submit("DNS_CHECK", "d2", trigger="manual", domain_id=2)
    SslTask.objects.filter(id=t2.id).update(task_status="RUNNING")
    with pytest.raises(BizError) as e:
        cancel_task(SslTask.objects.get(id=t2.id))
    assert e.value.code == 3003


def test_log_redaction_and_seq(db, celery_stub):
    from apps.cscm.models import SslTask, TaskLog
    from apps.cscm.tasks.framework import append_log

    t = submit("DNS_CHECK", "d", trigger="manual", domain_id=3)
    append_log(t.id, "token=abc123")
    append_log(t.id, "second")
    assert list(TaskLog.objects.filter(task_id=t.id).order_by("seq").values_list("message", flat=True)) == ["token=***", "second"]
