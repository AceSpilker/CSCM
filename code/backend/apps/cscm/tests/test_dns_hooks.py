"""阿里云 Hook 适配器与策略 B 申请通道（docs/workflows DNS-01 双策略）。"""
import json
from types import SimpleNamespace

import pytest

from apps.cscm.models import DnsProvider
from apps.cscm.services import dns_hooks
from apps.cscm.services.certbot import build_manual_issue_command


def _provider(cred: dict, zone: str = "example.com"):
    return SimpleNamespace(provider_type="aliyun", zone_name=zone, credential_ciphertext=json.dumps(cred),
                           propagation_seconds=60)


def test_create_txt_splits_rr_by_zone(monkeypatch):
    calls = []

    def fake(credential, action, extra=None, timeout=10):
        calls.append((action, extra))
        return {"RecordId": "r1"}

    monkeypatch.setattr(dns_hooks, "_aliyun_request", fake)
    ok = dns_hooks.create_txt(_provider({"access_key_id": "a", "access_key_secret": "b"}, "example.com"),
                              "_acme-challenge.www.example.com", "tok-1")
    assert ok and calls == [("AddDomainRecord", {"DomainName": "example.com", "RR": "_acme-challenge.www",
                                                 "Type": "TXT", "Value": "tok-1", "TTL": 600})]  # 阿里云 TTL 下限 600


def test_delete_txt_only_removes_matching_value(monkeypatch):
    deletes = []

    def fake(credential, action, extra=None, timeout=10):
        if action == "DescribeDomainRecords":
            return {"DomainRecords": {"Record": [{"RecordId": "keep", "Value": "other"},
                                                 {"RecordId": "kill", "Value": "tok-1"}]}}
        deletes.append(extra["RecordId"])
        return {}

    monkeypatch.setattr(dns_hooks, "_aliyun_request", fake)
    assert dns_hooks.delete_txt(_provider({"access_key_id": "a", "access_key_secret": "b"}), "_acme-challenge.example.com", "tok-1")
    assert deletes == ["kill"]


def test_auth_is_idempotent(monkeypatch):
    """certbot 按域名逐个调用 auth Hook：已有相同 TXT 时不再重复创建（docs/workflows 并发与幂等）。"""
    created = []
    monkeypatch.setattr(dns_hooks, "list_txt", lambda provider, n: ["tok-1"])
    monkeypatch.setattr(dns_hooks, "create_txt", lambda provider, n, v, ttl=120: created.append(n))
    monkeypatch.setattr(dns_hooks, "wait_propagation", lambda provider, names, timeout=None: True)
    names = dns_hooks.auth(_provider({"access_key_id": "a", "access_key_secret": "b"}), ["example.com"], "tok-1")
    assert names == ["_acme-challenge.example.com"] and created == []


def test_hook_not_implemented_message(monkeypatch):
    from types import SimpleNamespace as NS

    p = NS(provider_type="dnspod", zone_name="x.com", credential_ciphertext="{}")
    try:
        dns_hooks.create_txt(p, "_acme-challenge.x.com", "v")
        raise AssertionError("should raise")
    except NotImplementedError as exc:
        assert "尚未实现" in str(exc) and "Cloudflare / 阿里云" in str(exc)


def test_build_manual_issue_command():
    cmd = build_manual_issue_command(domains=["a.example.com", "b.example.com"], cert_name="a.example.com",
                                     email="e@x.com", staging=True, auth_hook="/h/dns-auth.py", cleanup_hook="/h/dns-cleanup.py")
    assert "--manual" in cmd and "/h/dns-auth.py" in cmd and "/h/dns-cleanup.py" in cmd and "--staging" in cmd
    assert cmd.count("-d") == 2 and "-da.example.com" not in cmd  # -d 必须空格分隔（certbot 5.x argparse）


def test_issue_command_email_fallback():
    """未配置 ACME 邮箱时按 certbot 规范无邮箱注册（LE 拒绝 *.local 假邮箱，docs/backend.html acme）。"""
    from apps.cscm.services.certbot import build_issue_command

    with_email = build_manual_issue_command(domains=["a.com"], cert_name="a.com", email="e@x.com", staging=False,
                                            auth_hook="/h/a.py", cleanup_hook="/h/c.py")
    assert with_email[with_email.index("-m") + 1] == "e@x.com" and "--register-unsafely-without-email" not in with_email
    no_email = build_manual_issue_command(domains=["a.com"], cert_name="a.com", email="", staging=False,
                                          auth_hook="/h/a.py", cleanup_hook="/h/c.py")
    assert "--register-unsafely-without-email" in no_email and "-m" not in no_email
    plugin_no_email = build_issue_command(domains=["a.com"], cert_name="a.com", email="", staging=False,
                                          dns_plugin="dns-cloudflare", ini_path="/tmp/cred.ini")
    assert "--register-unsafely-without-email" in plugin_no_email and "-m" not in plugin_no_email


@pytest.mark.django_db
def test_domain_occupied_matches_non_archived_only(server):
    """回归：占用判断用 certificate_id__in（项目无 certificate 关联名），ARCHIVED 证书不算占用。"""
    from apps.cscm.models import Certificate, CertificateDomain, Domain
    from apps.cscm.services.issue import domain_occupied

    d = Domain.objects.create(domain_name="occ.example.com", server_id=server.id,
                              dns_provider_id=DnsProvider.objects.create(
                                  provider_name="cf2", provider_type="cloudflare", strategy="certbot_plugin",
                                  zone_name="example.com", auth_type="token", credential_ciphertext="{}").id)
    cert = Certificate.objects.create(certificate_name="c1", lineage_name="occ.example.com",
                                      primary_domain="occ.example.com", server_id=server.id,
                                      acme_environment="staging", status="ACTIVE", expiry_level="NORMAL")
    CertificateDomain.objects.create(certificate_id=cert.id, domain_id=d.id, is_primary=True)
    assert domain_occupied(d.id) is True

    cert.status = "ARCHIVED"
    cert.save(update_fields=["status", "update_time"])
    assert domain_occupied(d.id) is False


@pytest.mark.django_db
def test_sync_certificate_domains_revives_soft_deleted_row(server):
    """回归：归档后同 lineage 重签，关联行软删（del_flag=1）仍在唯一键内——upsert 必须复活而不是 INSERT（1062）。"""
    from apps.cscm.models import Certificate, CertificateDomain, DnsProvider, Domain
    from apps.cscm.services.issue import _sync_certificate_domains

    p = DnsProvider.objects.create(provider_name="cf3", provider_type="cloudflare", strategy="certbot_plugin",
                                   zone_name="example.com", auth_type="token", credential_ciphertext="{}")
    d = Domain.objects.create(domain_name="rev.example.com", server_id=server.id, dns_provider_id=p.id)
    cert = Certificate.objects.create(certificate_name="c2", lineage_name="rev.example.com",
                                      primary_domain="rev.example.com", server_id=server.id,
                                      acme_environment="staging", status="ARCHIVED", expiry_level="")
    # 当前归档形态：del_flag=1、certificate_id 保持正值——软删行仍占唯一键 (cert, domain)，upsert 必须复活它
    cd = CertificateDomain.objects.create(certificate_id=cert.id, domain_id=d.id, is_primary=True)
    cd.del_flag = True
    cd.save(update_fields=["del_flag", "update_time"])
    logs = []
    _sync_certificate_domains(cert, ["rev.example.com"], "rev.example.com", lambda m, level="INFO": logs.append(m))
    cert.refresh_from_db()
    cd.refresh_from_db()
    assert cd.del_flag is False and cd.is_primary is True and cd.certificate_id == cert.id
    assert CertificateDomain.objects.filter(certificate_id=cert.id, del_flag=False).count() == 1


@pytest.mark.django_db
def test_sync_certificate_domains_legacy_negated_row(server):
    """旧归档形态（certificate_id 取负）：upsert 新建正键行，旧负值行保留为历史记录，不产生唯一键冲突。"""
    from apps.cscm.models import Certificate, CertificateDomain, DnsProvider, Domain
    from apps.cscm.services.issue import _sync_certificate_domains

    p = DnsProvider.objects.create(provider_name="cf4", provider_type="cloudflare", strategy="certbot_plugin",
                                   zone_name="example.com", auth_type="token", credential_ciphertext="{}")
    d = Domain.objects.create(domain_name="legacy.example.com", server_id=server.id, dns_provider_id=p.id)
    cert = Certificate.objects.create(certificate_name="c3", lineage_name="legacy.example.com",
                                      primary_domain="legacy.example.com", server_id=server.id,
                                      acme_environment="staging", status="ARCHIVED", expiry_level="")
    CertificateDomain.objects.create(certificate_id=-cert.id, domain_id=d.id, del_flag=True)
    logs = []
    _sync_certificate_domains(cert, ["legacy.example.com"], "legacy.example.com", lambda m, level="INFO": logs.append(m))
    assert CertificateDomain.objects.filter(certificate_id=cert.id, domain_id=d.id, del_flag=False).exists()
    assert CertificateDomain.all_objects.filter(certificate_id=-cert.id, del_flag=True).exists()


@pytest.mark.django_db
def test_domain_occupied_allows_first_issuance(server):
    """回归：首次签发时 existing 为 None，exclude_cert_id=None 不报错；同域名已被占 → True，未占 → False。"""
    from apps.cscm.models import Certificate, CertificateDomain, DnsProvider, Domain
    from apps.cscm.services.issue import domain_occupied

    p = DnsProvider.objects.create(provider_name="cf5", provider_type="cloudflare", strategy="certbot_plugin",
                                   zone_name="example.com", auth_type="token", credential_ciphertext="{}")
    d = Domain.objects.create(domain_name="first.example.com", server_id=server.id, dns_provider_id=p.id)
    assert domain_occupied(d.id, exclude_cert_id=None) is False      # 空表 + None 排除值
    c = Certificate.objects.create(certificate_name="c4", lineage_name="first.example.com",
                                   primary_domain="first.example.com", server_id=server.id,
                                   acme_environment="production", status="ACTIVE", expiry_level="NORMAL")
    CertificateDomain.objects.create(certificate_id=c.id, domain_id=d.id, is_primary=True)
    assert domain_occupied(d.id, exclude_cert_id=None) is True       # 被占
    assert domain_occupied(d.id, exclude_cert_id=c.id) is False      # 排除自身（重签）
