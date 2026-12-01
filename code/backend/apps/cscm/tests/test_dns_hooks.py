"""阿里云 Hook 适配器与策略 B 申请通道（docs/workflows DNS-01 双策略）。"""
import json
from types import SimpleNamespace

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
