"""共享密钥加密盒：TOTP 等框架级密文的 Fernet 加密存储（原 Prism Portal P4 实现）。

密钥文件 data/keys/portal.key 自动生成（0600）；密钥更换后旧密文解密失败返回空（需重录）。
CSCM 业务凭证（SSH 私钥 / DNS Token）不用此盒，统一走 cscm 的 AES-GCM SecretMixin。
"""
from pathlib import Path

from django.conf import settings

_KEY_REL = Path("data") / "keys" / "portal.key"


def _key_path() -> Path:
    return Path(getattr(settings, "BASE_DIR", Path(__file__).resolve().parents[3])) / _KEY_REL


def _fernet():
    from cryptography.fernet import Fernet

    path = _key_path()
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        key = Fernet.generate_key()
        path.write_bytes(key)
        try:
            path.chmod(0o600)
        except OSError:
            pass
        return Fernet(key)
    return Fernet(path.read_bytes())


def encrypt_secret(plain: str) -> str:
    return _fernet().encrypt(plain.encode()).decode() if plain else ""


def decrypt_secret(cipher: str) -> str:
    if not cipher:
        return ""
    try:
        return _fernet().decrypt(cipher.encode()).decode()
    except Exception:  # 密钥更换/密文损坏 → 返回空，调用方按未配置处理
        return ""
