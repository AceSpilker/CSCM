"""DNS 适配器注册表与凭证测试（docs/backend.html dns · docs/modules.html 测试凭证四步）。"""
from unittest import mock

import pytest

from apps.cscm.services import dns_adapters as da


def test_registry_shape():
    reg = da.adapters_registry()
    codes = {r["code"] for r in reg}
    assert {"cloudflare", "aliyun", "dnspod", "huaweicloud", "route53"} <= codes
    cf = next(r for r in reg if r["code"] == "cloudflare")
    assert cf["strategy"] == "certbot_plugin" and cf["plugin"] == "dns-cloudflare"
    assert next(r for r in reg if r["code"] == "aliyun")["strategy"] == "manual_hook"


def test_validate_fields_camel_and_snake():
    assert da.validate_fields("aliyun", {"accessKeyId": "ak", "access_key_secret": "sk"}) == []
    assert da.validate_fields("aliyun", {"accessKeyId": "ak"}) == ["AccessKey Secret"]
    assert da.validate_fields("cloudflare", {"token": "t"}) == []


def test_aliyun_live_flow_with_mock(monkeypatch):
    """阿里云凭证测试：AccessKey 校验 → Zone 可读 → 探测 TXT 创建并删除（全部 mock，不触网）。"""
    calls = []

    def fake(credential, action, extra=None, timeout=10):
        calls.append(action)
        if action == "DescribeDomains":
            return {"TotalCount": 1}
        if action == "DescribeDomainRecords":
            return {"TotalCount": 0}
        if action == "AddDomainRecord":
            return {"RecordId": "r1"}
        if action == "DeleteDomainRecord":
            return {"RequestId": "x"}
        raise AssertionError(action)

    monkeypatch.setattr(da, "_aliyun_request", fake)
    r = da.test_credentials("aliyun", {"access_key_id": "a", "access_key_secret": "b"}, "example.com")
    assert r["ok"] and r["mode"] == "live"
    assert set(calls) == {"DescribeDomains", "DescribeDomainRecords", "AddDomainRecord", "DeleteDomainRecord"}


def test_aliyun_live_flow_error(monkeypatch):
    def fake(credential, action, extra=None, timeout=10):
        return {"Code": "InvalidAccessKeyId.NotFound", "Message": "The AccessKeyId does not exist"}
    monkeypatch.setattr(da, "_aliyun_request", fake)
    r = da.test_credentials("aliyun", {"access_key_id": "a", "access_key_secret": "b"}, "example.com")
    assert not r["ok"] and r["failedAt"] == "zone" and "InvalidAccessKeyId" in r["steps"][1]["detail"]


def test_aliyun_signature_is_deterministic():
    """同一 nonce / timestamp 下查询串稳定；AccessKeyId / Action 均参与排序后的签名串。"""
    cred = {"access_key_id": "testId", "access_key_secret": "testSecret"}
    q1 = da._aliyun_query(cred, "DescribeDomains", {"PageSize": 1}, nonce="nonce-1", timestamp="2026-12-01T00:00:00Z")
    q2 = da._aliyun_query(cred, "DescribeDomains", {"PageSize": 1}, nonce="nonce-1", timestamp="2026-12-01T00:00:00Z")
    assert q1 == q2 and "Action=DescribeDomains" in q1 and "AccessKeyId=testId" in q1
    q3 = da._aliyun_query(cred, "DescribeDomains", {"PageSize": 1}, nonce="nonce-2", timestamp="2026-12-01T00:00:00Z")
    assert q3 != q1  # nonce 变化 → 签名变化


def test_cloudflare_live_flow_with_mock():
    calls = []
    def fake(token, method, path, body=None, timeout=10):
        calls.append((method, path))
        if method == "GET" and path.startswith("/zones?"):
            return 200, {"success": True, "result": [{"id": "z1", "name": "example.com"}]}
        if method == "POST":
            return 200, {"success": True, "result": {"id": "r1"}}
        return 200, {"success": True}
    with mock.patch.object(da, "_cf_request", fake):
        r = da.test_credentials("cloudflare", {"api_token": "t"}, "example.com")
    assert r["ok"] and r["mode"] == "live" and {c[0] for c in calls} == {"GET", "POST", "DELETE"}


def test_cloudflare_permission_denied():
    def fake(token, method, path, body=None, timeout=10):
        if method == "GET":
            return 200, {"success": True, "result": [{"id": "z1", "name": "example.com"}]}
        return 403, {"success": False, "errors": [{"message": "forbidden"}]}
    with mock.patch.object(da, "_cf_request", fake):
        r = da.test_credentials("cloudflare", {"api_token": "t"}, "example.com")
    assert not r["ok"] and r["failedAt"] == "permission"
