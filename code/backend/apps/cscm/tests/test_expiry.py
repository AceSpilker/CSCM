"""到期级别阈值（docs/workflows.html 到期级别）：与文档表格逐行对齐。"""
from datetime import datetime, timedelta

import pytest
from django.utils import timezone

from apps.cscm.services.expiry import ATTENTION, LEVEL_SEVERITY, expiry_level, remaining_days


def _at(days: int) -> datetime:
    return timezone.make_aware(datetime.combine(timezone.localdate() + timedelta(days=days), datetime.min.time()).replace(hour=12))


def test_thresholds_follow_doc_table():
    assert expiry_level(_at(31)) == "NORMAL"
    assert expiry_level(_at(30)) == "REMIND"
    assert expiry_level(_at(15)) == "REMIND"
    assert expiry_level(_at(14)) == "WARN"
    assert expiry_level(_at(7)) == "WARN"
    assert expiry_level(_at(6)) == "CRITICAL"
    assert expiry_level(_at(1)) == "CRITICAL"
    assert expiry_level(_at(0)) == "EXPIRED"     # ≤ 0 天：已过期
    assert expiry_level(_at(-3)) == "EXPIRED"


def test_pending_cert_has_no_level():
    assert expiry_level(None) == ""
    assert remaining_days(None) is None


def test_severity_and_attention_sets():
    assert LEVEL_SEVERITY["NORMAL"] == ""
    assert {LEVEL_SEVERITY[x] for x in ("REMIND", "WARN")} == {"WARN"}
    assert {LEVEL_SEVERITY[x] for x in ("CRITICAL", "EXPIRED")} == {"CRITICAL"}
    assert set(ATTENTION) == {"REMIND", "WARN", "CRITICAL"}


@pytest.mark.django_db
def test_precheck_production_requires_authorization(server):
    """docs §22.3：Production 签发 = 管理员授权开关 + 提交二次确认（向导传 confirmProduction）。"""
    from apps.system.models import Config
    from apps.cscm.models import DnsProvider
    from apps.cscm.services.issue import precheck

    p = DnsProvider.objects.create(provider_name="cf", provider_type="cloudflare", strategy="certbot_plugin",
                                   zone_name="example.com", auth_type="token", credential_ciphertext="{}")
    kw = dict(domain_names=["nas.example.com"], server_id=server.id, dns_provider_id=p.id, environment="production")
    assert not precheck(**kw)["ok"]                      # 默认未授权 → 拦截
    Config.objects.update_or_create(key="cert.acme.production_authorized",
                                    defaults={"value": "true", "name": "Production 签发授权", "is_builtin": True})
    result = precheck(**kw)
    assert result["ok"]
    assert next(c for c in result["checks"] if c["item"] == "Production 授权")["ok"] is True
