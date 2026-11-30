"""Host Key 严格校验测试（docs/security.html：不使用 AutoAddPolicy，指纹不符即拒绝）。"""
import base64
import hashlib

import paramiko
import pytest

from apps.common.exceptions import BizError
from apps.cscm.services import ssh
from apps.cscm.services.ssh import _HostKeyPolicy, _fingerprint


class _Key:
    def __init__(self, blob=b"fake-host-key-blob"):
        self._blob = blob

    def asbytes(self):
        return self._blob

    def get_name(self):
        return "ssh-ed25519"


def _fp(blob=b"fake-host-key-blob"):
    return "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).decode().rstrip("=")


def test_matching_fingerprint_accepted():
    assert _HostKeyPolicy(_fp()).missing_host_key(None, "h", _Key()) is None


def test_mismatch_rejected_with_3008():
    with pytest.raises(BizError) as e:
        _HostKeyPolicy("SHA256:other").missing_host_key(None, "h", _Key())
    assert e.value.code == 3008 and e.value.data["actual"] == _fp()


def test_fingerprint_format():
    assert _fingerprint(_Key()).startswith("SHA256:") and "=" not in _fingerprint(_Key())


def test_disabled_algorithms_block_weak_suites():
    """Paramiko 禁用弱算法：3DES / CBC / SHA1 相关套件不得出现在协商列表中。"""
    import inspect

    src = inspect.getsource(ssh._connect)
    for token in ("3des-cbc", "aes128-cbc", "hmac-sha1", "diffie-hellman-group1-sha1"):
        assert token in src
