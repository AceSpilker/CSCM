"""CSCM 测试公共夹具：临时主密钥、超级用户、Celery 投递打桩（不触达 broker / worker）。"""
from unittest import mock

import pytest
from django.utils import timezone

from apps.common.tests.keysetup import ensure_test_master_key


class _FakeResult:
    id = "celery-fake"


@pytest.fixture(autouse=True)
def celery_stub(monkeypatch):
    """submit() 中的 broker 连通检查与 send_task 全部打桩；任务只落库不投递。"""
    ensure_test_master_key()
    fake_app = mock.MagicMock()
    fake_app.connection.return_value.ensure_connection.return_value = None
    fake_app.send_task.return_value = _FakeResult()
    monkeypatch.setattr("apps.cscm.tasks.framework.current_app", fake_app)
    monkeypatch.setattr("apps.cscm.services.tasks.current_app", fake_app)
    return fake_app


@pytest.fixture
def superuser(db):
    from apps.system.models import User

    return User.objects.create_superuser(username="root", password="Root@2026#x", nickname="管理员")


@pytest.fixture
def server(db, superuser):
    from apps.cscm.models import SshCredential, Server

    cred = SshCredential.objects.create(credential_name="deploy_t", key_type="ed25519", private_key_version="k1",
                                        private_key_ciphertext="-----BEGIN OPENSSH PRIVATE KEY-----\\nx\\n-----END OPENSSH PRIVATE KEY-----",
                                        public_key_fingerprint="SHA256:t")
    return Server.objects.create(server_name="node-1", host="203.0.113.10", ssh_port=22, ssh_username="deploy",
                                 credential_id=cred.id, host_key_fingerprint="SHA256:aaa", status="ENABLED",
                                 ssh_status="ONLINE", create_time=timezone.now(), update_time=timezone.now())


@pytest.fixture
def cert(db, server):
    from apps.cscm.models import Certificate

    return Certificate.objects.create(certificate_name="api.example.com", lineage_name="api.example.com",
                                      primary_domain="api.example.com", server_id=server.id,
                                      acme_environment="staging", status="ACTIVE", expiry_level="NORMAL",
                                      not_before=timezone.now(), not_after=timezone.now() + timezone.timedelta(days=60),
                                      deployed_version="20260101000000", create_time=timezone.now(), update_time=timezone.now())
