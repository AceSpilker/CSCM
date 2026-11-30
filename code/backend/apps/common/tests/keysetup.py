"""测试用主密钥：每个测试进程生成一次临时 kid:k1 密钥文件（不触碰开发环境 var/keys/master.key）。"""
import base64
import os
import tempfile
from pathlib import Path

_done = False


def ensure_test_master_key():
    global _done
    if _done:
        return
    fd, path = tempfile.mkstemp(prefix="cscm-test-master-", suffix=".key")
    with os.fdopen(fd, "w") as f:
        f.write("k1:" + base64.urlsafe_b64encode(b"T" * 32).decode() + "\n")
    os.environ["CSCM_MASTER_KEY_FILE"] = path
    _done = True
