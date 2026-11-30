"""接口契约测试（docs/api.html：202 受理、3009 二次确认、3014 状态、3010 关联、403 权限、分页默认 20）。"""
import pytest
from rest_framework.test import APIClient

from apps.cscm.models import Deployment


@pytest.fixture
def api(superuser):
    c = APIClient()
    c.force_authenticate(superuser)
    return c


def _task_count():
    from apps.cscm.models import SslTask

    return SslTask.objects.count()


def test_async_endpoints_return_202(api, celery_stub, server, cert):
    before = _task_count()
    r = api.post("/api/v1/servers/1/check/")
    assert r.status_code == 202 and r.json()["code"] == 0 and r.json()["msgCode"] == "TASK.ACCEPTED"
    body = r.json()["data"]
    assert {"task_id", "task_no", "task_type", "taskId", "taskNo"} <= set(body)
    assert _task_count() == before + 1
    from apps.cscm.models import SslTask

    SslTask.objects.all().update(task_status="SUCCESS")
    assert api.post("/api/v1/certificates/1/verify/").status_code == 202
    SslTask.objects.all().update(task_status="SUCCESS")
    assert api.post("/api/v1/certificates/1/check/").status_code == 202


def test_deploy_requires_confirm_body(api, celery_stub, cert):
    r = api.post("/api/v1/certificates/1/deploy/", {"x": 1}, format="json")
    assert r.status_code == 200 and r.json()["code"] == 3009 and r.json()["msgCode"] == "COMMON.CONFIRM_REQUIRED"
    assert _task_count() == 0


def test_deploy_preview_is_side_effect_free(api, celery_stub, cert):
    r = api.post("/api/v1/certificates/1/deploy/", {"preview": True}, format="json")
    assert r.status_code == 200 and r.json()["data"]["server"]["id"] == cert.server_id
    assert _task_count() == 0


def test_archive_requires_confirm_and_releases_domain(api, celery_stub, cert):
    r = api.post("/api/v1/certificates/1/archive/", {}, format="json")
    assert r.json()["code"] == 3009
    r = api.post("/api/v1/certificates/1/archive/", {"confirm": True}, format="json")
    assert r.json()["code"] == 0
    cert.refresh_from_db()
    assert cert.status == "ARCHIVED" and cert.auto_renew is False and cert.auto_deploy is False
    # 删除：已归档且无生效部署 → 逻辑删除，lineage 唯一键改写
    r = api.delete("/api/v1/certificates/1/", {"confirm": True}, format="json")
    assert r.json()["code"] == 0
    from apps.cscm.models import Certificate

    gone = Certificate.all_objects.get(id=cert.id)
    assert gone.del_flag is True and gone.lineage_name.endswith(f"__del__{cert.id}")


def test_delete_non_archived_rejected_3014(api, celery_stub, cert):
    r = api.delete("/api/v1/certificates/1/", {"confirm": True}, format="json")
    assert r.json()["code"] == 3014


def test_renew_force_requires_confirm(api, celery_stub, cert):
    r = api.post("/api/v1/certificates/1/renew/", {"force": True}, format="json")
    assert r.json()["code"] == 3009
    assert api.post("/api/v1/certificates/1/renew/", {"force": False}, format="json").status_code == 202


def test_rollback_rules(api, celery_stub, cert, server):
    import django.utils.timezone as tz

    d = Deployment.objects.create(deploy_no="D-20260101-0001", certificate_id=cert.id, server_id=server.id,
                                  release_version="20251231235959", prev_version="", checksum_sha256="x",
                                  deploy_status="SUCCESS", create_time=tz.now(), update_time=tz.now())
    # 当前版本不可回滚（cert.deployed_version == d.release_version）
    from apps.cscm.models import Certificate

    Certificate.objects.filter(id=cert.id).update(deployed_version="20251231235959")
    r = api.post(f"/api/v1/deployments/{d.id}/rollback/", {"confirm": True}, format="json")
    assert r.json()["code"] == 3014
    Certificate.objects.filter(id=cert.id).update(deployed_version="20260101000000")
    assert api.post(f"/api/v1/deployments/{d.id}/rollback/", {}, format="json").json()["code"] == 3009
    r = api.post(f"/api/v1/deployments/{d.id}/rollback/", {"confirm": True, "reason": "证书异常"}, format="json")
    assert r.status_code == 202
    from apps.cscm.models import SslTask

    assert SslTask.objects.get(task_type="CERT_ROLLBACK").params["targetVersion"] == "20251231235959"
    # 列表返回操作可用性
    row = api.get("/api/v1/deployments/").json()["data"]["list"][0]
    assert row["canRollback"] is True and row["canRedeploy"] is False


def test_server_delete_requires_confirm_and_relations(api, celery_stub, server, cert):
    assert api.delete("/api/v1/servers/1/").json()["code"] == 3009
    r = api.delete("/api/v1/servers/1/", {"confirm": True}, format="json")
    assert r.json()["code"] == 3010 and r.json()["data"]["certificates"] == 1


def test_change_fingerprint_needs_confirm_and_double_entry(api, celery_stub, server):
    r = api.patch("/api/v1/servers/1/", {"hostKeyFingerprint": "SHA256:new"}, format="json")
    assert r.json()["code"] == 3009
    r = api.patch("/api/v1/servers/1/", {"hostKeyFingerprint": "SHA256:new", "confirm": True}, format="json")
    assert r.json()["code"] == 422
    r = api.patch("/api/v1/servers/1/", {"hostKeyFingerprint": "SHA256:new", "confirm": True, "fingerprintConfirm": "SHA256:new"}, format="json")
    assert r.json()["code"] == 0 and r.json()["data"]["hostKeyFingerprint"] == "SHA256:new"


def test_fetch_host_key_ssrf_guarded(api, celery_stub):
    Config = __import__("apps.system.models", fromlist=["Config"]).Config
    Config.objects.get_or_create(key="security.allow_cidrs", defaults={"name": "x", "value": "", "is_builtin": True})
    r = api.post("/api/v1/servers/fetch_host_key/", {"host": "127.0.0.1", "sshPort": 2222}, format="json")
    assert r.json()["code"] == 1001 and r.json()["msgCode"] == "SECURITY.SSRF_BLOCKED"


def test_viewer_gets_403_on_writes(db, celery_stub, cert, django_user_model):
    viewer = django_user_model.objects.create_user(username="viewer", password="V@2026#xxxx")
    c = APIClient()
    c.force_authenticate(viewer)
    assert c.get("/api/v1/certificates/").status_code == 403          # 未授予任何权限
    assert c.post("/api/v1/certificates/1/archive/", {"confirm": True}, format="json").status_code == 403


def test_pagination_default_20(api, celery_stub, server):
    from apps.cscm.models import Domain

    import django.utils.timezone as tz

    for i in range(25):
        Domain.objects.create(domain_name=f"d{i}.example.com", server_id=server.id, dns_provider_id=1, status="ACTIVE",
                              create_time=tz.now(), update_time=tz.now())
    data = api.get("/api/v1/domains/").json()["data"]
    assert data["page_size"] == 20 and len(data["list"]) == 20 and data["total"] == 25
    assert len(api.get("/api/v1/domains/?page=2").json()["data"]["list"]) == 5


def test_error_codes_registry_matches_doc():
    from apps.cscm import errors as e

    assert e.TASK_ALREADY_RUNNING[:2] == (3001, "TASK.ALREADY_RUNNING")
    assert e.TASK_NOT_RETRYABLE[:2] == (3002, "TASK.NOT_RETRYABLE")
    assert e.TASK_NOT_CANCELLABLE[:2] == (3003, "TASK.NOT_CANCELLABLE")
    assert e.DOMAIN_ALREADY_COVERED[:2] == (3004, "CERT.DOMAIN_ALREADY_COVERED")
    assert e.HOST_KEY_MISMATCH[:2] == (3008, "SERVER.HOST_KEY_MISMATCH")
    assert e.CONFIRM_REQUIRED[:2] == (3009, "COMMON.CONFIRM_REQUIRED")
    assert e.HAS_RELATIONS[:2] == (3010, "SERVER.HAS_RELATIONS")
    assert e.SERVER_OFFLINE[:2] == (3013, "DEPLOY.SERVER_OFFLINE")
    assert e.REDIS_UNAVAILABLE[:2] == (3015, "SYSTEM.REDIS_UNAVAILABLE")
    from apps.common.msg_codes import MSGS

    for const in (e.TASK_ALREADY_RUNNING, e.TASK_NOT_RETRYABLE, e.DOMAIN_ALREADY_COVERED, e.HOST_KEY_MISMATCH,
                  e.CONFIRM_REQUIRED, e.HAS_RELATIONS, e.DNS_CREDENTIAL_INVALID, e.DNS_ZONE_NOT_MATCHED, e.SERVER_OFFLINE,
                  e.STATUS_INVALID, e.REDIS_UNAVAILABLE):
        assert const[1] in MSGS, const[1]
