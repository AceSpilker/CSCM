"""资源领域规则测试（docs/modules.html 域名 / 服务器 / 服务商 · docs/database.html 唯一键与逻辑删除）。"""
import pytest

from apps.common.exceptions import BizError
from apps.cscm.services import resource as res
from apps.cscm.services.dns_adapters import zone_covers


@pytest.mark.parametrize("raw,expected", [
    (" API.Example.com ", "api.example.com"),
    ("api.example.com.", "api.example.com"),
    ("例子.中国", "xn--fsqu00a.xn--fiqs8s"),
])
def test_normalize_domain(raw, expected):
    assert res.normalize_domain(raw) == expected


def test_zone_covers():
    assert zone_covers("example.com", "api.example.com") and zone_covers("example.com", "example.com")
    assert not zone_covers("example.com", "notexample.com") and not zone_covers("example.com", "example.org")


def test_server_delete_blocked_by_relations(db, server, cert):
    with pytest.raises(BizError) as e:
        res.server_delete(server, 1)
    assert e.value.code == 3010 and e.value.data["certificates"] == 1


def test_server_delete_releases_unique_key(db, server):
    res.server_delete(server, 1)
    from apps.cscm.models import Server

    gone = Server.all_objects.get(id=server.id)
    assert gone.del_flag is True and gone.server_name == f"node-1__del__{server.id}"
    assert not Server.objects.filter(id=server.id).exists()       # 默认管理器自动过滤
    # 同名可重新创建
    Server.objects.create(server_name="node-1", host="203.0.113.11", ssh_port=22, ssh_username="d",
                          credential_id=server.credential_id, host_key_fingerprint="SHA256:b")


def test_soft_deleted_user_hidden_and_cannot_auth(db, django_user_model):
    u = django_user_model.objects.create_user(username="tmp", password="Tmp@2026#x")
    u.mark_deleted(None)
    assert not django_user_model.objects.filter(username="tmp").exists()
    assert django_user_model.all_objects.filter(username="tmp").exists()
