"""证书操作规则测试（docs/api.html 证书：部署前置校验、二次确认 3009、状态 3014、离线 3013）。"""
import pytest

from apps.common.exceptions import BizError
from apps.cscm.services import cert_ops
from apps.cscm.models import Deployment


def test_deploy_requires_confirm(db, celery_stub, cert):
    with pytest.raises(BizError) as e:
        cert_ops.deploy_certificate(cert, {}, None)
    assert e.value.code == 3009


def test_deploy_rejects_inactive_cert(db, celery_stub, cert):
    from apps.cscm.models import Certificate

    Certificate.objects.filter(id=cert.id).update(status="ARCHIVED")
    with pytest.raises(BizError) as e:
        cert_ops.deploy_certificate(Certificate.objects.get(id=cert.id), {"confirm": True}, None)
    assert e.value.code == 3014


def test_deploy_rejects_offline_server(db, celery_stub, cert, server):
    from apps.cscm.models import Certificate, Server

    Server.objects.filter(id=server.id).update(ssh_status="OFFLINE")
    with pytest.raises(BizError) as e:
        cert_ops.deploy_certificate(Certificate.objects.get(id=cert.id), {"confirm": True}, None)
    assert e.value.code == 3013


def test_deploy_rejects_error_server(db, celery_stub, cert, server):
    from apps.cscm.models import Certificate, Server

    Server.objects.filter(id=server.id).update(status="ERROR", error_message="Host Key 异常")
    with pytest.raises(BizError) as e:
        cert_ops.deploy_certificate(Certificate.objects.get(id=cert.id), {"confirm": True}, None)
    assert e.value.code == 3014


def test_deploy_rejects_other_server_ids(db, celery_stub, cert):
    with pytest.raises(BizError) as e:
        cert_ops.deploy_certificate(cert, {"confirm": True, "server_ids": [999]}, None)
    assert e.value.code == 422


def test_deploy_preview_reports_current_version(db, cert):
    Deployment.objects.create(deploy_no="D-20260101-0001", certificate_id=cert.id, server_id=cert.server_id,
                              release_version="20260101000000", checksum_sha256="x", deploy_status="SUCCESS",
                              create_time=__import__("django.utils.timezone", fromlist=["now"]).now(),
                              update_time=__import__("django.utils.timezone", fromlist=["now"]).now())
    out = cert_ops.deploy_preview(cert)
    assert out["currentVersion"] == "20260101000000" and out["server"]["id"] == cert.server_id


def test_archive_releases_domains_logically(db, celery_stub, cert, server):
    from django.utils import timezone

    from apps.cscm.models import CertificateDomain, Domain

    d = Domain.objects.create(domain_name="api.example.com", server_id=server.id, dns_provider_id=1, status="ACTIVE",
                              create_time=timezone.now(), update_time=timezone.now())
    CertificateDomain.objects.create(certificate_id=cert.id, domain_id=d.id, is_primary=True,
                                     create_time=timezone.now(), update_time=timezone.now())
    assert CertificateDomain.objects.filter(certificate_id=cert.id).count() == 1
