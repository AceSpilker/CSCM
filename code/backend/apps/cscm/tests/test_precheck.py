"""申请前预检规则测试（docs/modules.html 证书申请向导：域名占用、同服务器、Zone 归属、服务器状态、服务商凭证）。"""
import django.utils.timezone as tz

from apps.cscm.models import CertificateDomain, Domain, DnsProvider
from apps.cscm.services.issue import precheck


def _provider(**kw):
    return DnsProvider.objects.create(provider_name="cf", provider_type="cloudflare", strategy="certbot_plugin",
                                      certbot_plugin="dns-cloudflare", zone_name="example.com", auth_type="token",
                                      credential_ciphertext='{"api_token": "x"}', credential_version="k1",
                                      credential_status="VALID", propagation_seconds=60, status="ENABLED",
                                      create_time=tz.now(), update_time=tz.now(), **kw)


def _checks(result):
    return {c["item"]: c for c in result["checks"]}


def test_precheck_passes_for_free_domain(db, server):
    p = _provider()
    checks = _checks(precheck(domain_names=["api.example.com"], server_id=server.id, dns_provider_id=p.id, environment="staging"))
    assert checks["目标服务器"]["ok"] and checks["DNS 服务商"]["ok"] and checks["Zone 归属"]["ok"] and checks["服务商凭证"]["ok"]


def test_precheck_flags_covered_domain(db, server, cert):
    p = _provider()
    d = Domain.objects.create(domain_name="api.example.com", server_id=server.id, dns_provider_id=p.id, status="ACTIVE",
                              create_time=tz.now(), update_time=tz.now())
    CertificateDomain.objects.create(certificate_id=cert.id, domain_id=d.id, is_primary=True, create_time=tz.now(), update_time=tz.now())
    checks = _checks(precheck(domain_names=["api.example.com"], server_id=server.id, dns_provider_id=p.id, environment="staging"))
    assert not checks["域名未被占用"]["ok"] and "已被覆盖" in checks["域名未被占用"]["detail"]


def test_precheck_flags_zone_mismatch_and_invalid_credential(db, server):
    p = _provider()
    checks = _checks(precheck(domain_names=["api.other.org"], server_id=server.id, dns_provider_id=p.id, environment="staging"))
    assert not checks["Zone 归属"]["ok"]
    from apps.cscm.models import DnsProvider as P

    P.objects.filter(id=p.id).update(credential_status="INVALID")
    checks = _checks(precheck(domain_names=["api.example.com"], server_id=server.id, dns_provider_id=p.id, environment="staging"))
    assert not checks["服务商凭证"]["ok"]


def test_precheck_flags_disabled_or_error_server(db, server):
    p = _provider()
    from apps.cscm.models import Server

    Server.objects.filter(id=server.id).update(status="ERROR")
    checks = _checks(precheck(domain_names=["api.example.com"], server_id=server.id, dns_provider_id=p.id, environment="staging"))
    assert not checks["目标服务器"]["ok"]
