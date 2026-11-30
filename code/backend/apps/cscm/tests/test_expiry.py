"""到期级别阈值（docs/workflows.html 到期级别）：与文档表格逐行对齐。"""
from datetime import datetime, timedelta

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
