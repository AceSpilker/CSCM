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


def test_local_mode_for_hook_providers():
    r = da.test_credentials("aliyun", {"access_key_id": "a", "access_key_secret": "b"}, "example.com")
    assert r["ok"] and r["mode"] == "local"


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
