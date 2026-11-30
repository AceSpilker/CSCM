"""Redactor 单元测试（docs/backend.html 日志与脱敏：用真实格式的假私钥验证过滤器生效）。"""
from apps.common.redactor import RedactingFilter, redact, redact_obj
from apps.common.tests.keysetup import ensure_test_master_key

FAKE_KEY = "-----BEGIN PRIVATE KEY-----\nMIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7\n-----END PRIVATE KEY-----\n"


class TestRedactor:
    @classmethod
    def setup_class(cls):
        ensure_test_master_key()

    def test_pem_block_replaced(self):
        out = redact(f"upload:\n{FAKE_KEY}\nok")
        assert "BEGIN PRIVATE KEY" not in out and "MIIEvQ" not in out
        assert "[REDACTED PRIVATE KEY]" in out

    def test_json_sensitive_values(self):
        out = redact('{"password": "p@ss", "api_token": "tok", "host": "smtp.x.com", "port": 465}')
        assert '"password": "***"' in out and '"api_token": "***"' in out
        assert "p@ss" not in out and "\"tok\"" not in out
        assert '"host": "smtp.x.com"' in out

    def test_bare_key_value_and_bearer(self):
        out = redact("password=hunter2 token: abc123 Authorization: Bearer eyJhbGciOi.x.y")
        assert "hunter2" not in out and "abc123" not in out and "eyJhbGciOi.x.y" not in out
        assert "password=***" in out and "Bearer ***" in out

    def test_webhook_url_key_masked(self):
        out = redact("POST https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=abc123&x=1")
        assert "key=***" in out and "abc123" not in out

    def test_certbot_credentials_path_kept(self):
        out = redact("--dns-cloudflare-credentials /etc/letsencrypt/cf.ini --staging")
        assert out == "--dns-cloudflare-credentials /etc/letsencrypt/cf.ini --staging"

    def test_redact_obj_recursive(self):
        out = redact_obj({"username": "deploy", "privateKey": FAKE_KEY, "nested": {"access_key": "AK", "n": 1}})
        assert out["privateKey"] == "***" and out["nested"]["access_key"] == "***" and out["nested"]["n"] == 1

    def test_logging_filter_rewrites_record(self):
        import logging

        rec = logging.LogRecord("x", logging.INFO, __file__, 1, "token=%s", ("secret123",), None)
        assert RedactingFilter().filter(rec) is True
        assert "secret123" not in rec.getMessage()
