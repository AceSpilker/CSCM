"""SSRF 防护测试（docs/security.html：获取指纹 / 健康检查只允许已登记地址，内网与回环默认拒绝，allow_cidrs 放行）。"""
import pytest

from apps.common.exceptions import BizError
from apps.cscm.services import net_guard
from apps.system.models import Config


@pytest.fixture(autouse=True)
def _cidrs(db, monkeypatch):
    monkeypatch.setattr(net_guard, "resolve_host", lambda host: {"127.0.0.1": ["127.0.0.1"], "10.0.0.5": ["10.0.0.5"], "8.8.8.8": ["8.8.8.8"]}.get(host, [host]))
    Config.objects.filter(key="security.allow_cidrs").delete()


def test_loopback_blocked_by_default():
    with pytest.raises(BizError) as e:
        net_guard.check_outbound("127.0.0.1")
    assert e.value.msg_code == "SECURITY.SSRF_BLOCKED"


def test_private_blocked_unless_allowed():
    with pytest.raises(BizError):
        net_guard.check_outbound("10.0.0.5")
    Config.objects.create(key="security.allow_cidrs", name="x", value="10.0.0.0/8", is_builtin=True)
    assert net_guard.check_outbound("10.0.0.5")


def test_public_allowed():
    assert net_guard.check_outbound("8.8.8.8")
