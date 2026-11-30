"""凭证加密（docs/security.html）：AES-256-GCM 主密钥 + EncryptedTextField + SecretMixin。

- 存储格式 v1:<kid>:<nonce>:<ciphertext+tag>（各段 Base64URL），kid 标识主密钥版本；
- AAD 绑定 "表名:字段名:主键"，密文被篡改或挪到别的行 / 列时解密直接失败；
- 主密钥文件（CSCM_MASTER_KEY_FILE）内容逗号分隔的多版本 "kid:base64(32字节)"，
  第一个用于加密，全部可用于解密；文件权限 0600，由 generate_master_key 生成；
- 新增记录时主键尚不存在：SecretMixin.save() 两步走（空值 INSERT 拿主键 → 加密 UPDATE），
  全程明文只在内存中存在。
"""
import base64
import os
from pathlib import Path
from typing import ClassVar

from django.conf import settings
from django.db import models

_CIPHER_PREFIX = "v1:"

# 明文与密文在实例 __dict__ 里的缓存键
_DECRYPT_CACHE = "_decrypted_{}"


def master_key_path() -> Path:
    raw = os.environ.get("CSCM_MASTER_KEY_FILE") or getattr(
        settings, "CSCM_MASTER_KEY_FILE", "var/keys/master.key")
    path = Path(raw)
    if not path.is_absolute():
        path = Path(settings.BASE_DIR) / path
    return path


def load_master_keys() -> dict[str, bytes]:
    """读取主密钥文件 → {kid: 32字节密钥}。文件缺失视为未初始化（报错引导生成）。"""
    path = master_key_path()
    if not path.exists():
        raise FileNotFoundError(
            f"主密钥文件不存在：{path} —— 先执行 python manage.py generate_master_key")
    entries: dict[str, bytes] = {}
    for item in path.read_text(encoding="utf-8").strip().split(","):
        item = item.strip()
        if not item:
            continue
        kid, _, b64 = item.partition(":")
        key = base64.urlsafe_b64decode(b64)
        if len(key) != 32:
            raise ValueError(f"主密钥 {kid} 长度非法（应为 32 字节）")
        entries[kid] = key
    if not entries:
        raise ValueError(f"主密钥文件为空：{path}")
    return entries


class SecretBox:
    """AES-256-GCM 加解密盒：AAD 绑定行与列，密钥按 kid 多版本。"""

    @staticmethod
    def encrypt(value: str, aad: str) -> str:
        if value in (None, ""):
            return ""
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        keys = load_master_keys()
        kid = next(iter(keys))                       # 第一个版本用于加密
        nonce = os.urandom(12)
        ct = AESGCM(keys[kid]).encrypt(nonce, value.encode("utf-8"), aad.encode("utf-8"))
        b64 = base64.urlsafe_b64encode
        return _CIPHER_PREFIX + ":".join([
            kid, b64(nonce).decode(), b64(ct).decode()])

    @staticmethod
    def decrypt(token: str, aad: str) -> str:
        if token in (None, ""):
            return ""
        if not token.startswith(_CIPHER_PREFIX):
            raise ValueError("密文格式非法（缺少 v1: 前缀）")
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        try:
            kid, nonce_b64, ct_b64 = token[len(_CIPHER_PREFIX):].split(":")
        except ValueError as exc:
            raise ValueError("密文格式非法（应为 v1:kid:nonce:ct）") from exc
        keys = load_master_keys()
        if kid not in keys:
            raise ValueError(f"主密钥版本 {kid} 不存在（主密钥文件缺少该版本，无法解密）")
        b64d = base64.urlsafe_b64decode
        try:
            plain = AESGCM(keys[kid]).decrypt(
                b64d(nonce_b64), b64d(ct_b64), aad.encode("utf-8"))
        except InvalidTag as exc:
            raise ValueError(
                "凭证解密失败：主密钥不匹配、密文被篡改或被移动到其他行 / 列") from exc
        return plain.decode("utf-8")


class _SecretDescriptor:
    """透明加解密描述符：库内存密文，属性访问返回明文（AAD 绑定当前行主键）。"""

    def __init__(self, field):
        self.field = field

    def _aad(self, instance) -> str:
        return f"{instance._meta.db_table}:{self.field.attname}:{instance.pk}"

    def __get__(self, instance, cls=None):
        if instance is None:
            return self
        cache_key = _DECRYPT_CACHE.format(self.field.attname)
        if cache_key in instance.__dict__:
            return instance.__dict__[cache_key]
        raw = instance.__dict__.get(self.field.attname) or ""
        if raw.startswith(_CIPHER_PREFIX):
            plain = SecretBox.decrypt(raw, aad=self._aad(instance))
            instance.__dict__[cache_key] = plain
            return plain
        return raw

    def __set__(self, instance, value):
        instance.__dict__[self.field.attname] = value
        instance.__dict__.pop(_DECRYPT_CACHE.format(self.field.attname), None)


class EncryptedTextField(models.TextField):
    """库里只存密文的文本字段；读取经描述符透明解密（见模块 docstring）。"""

    def contribute_to_class(self, cls, name, **kwargs):
        super().contribute_to_class(cls, name, **kwargs)
        setattr(cls, self.attname, _SecretDescriptor(self))

    def from_db_value(self, value, expression, connection):
        # 返回原始密文，解密延迟到描述符按行主键进行（values()/update() 拿到的也是密文）
        return value or ""

    def pre_save(self, model_instance, add):
        value = getattr(model_instance, self.attname)
        if value in (None, ""):
            return ""
        if value.startswith(_CIPHER_PREFIX):         # 未修改过的字段：保持原密文
            return value
        return SecretBox.encrypt(
            value, aad=f"{model_instance._meta.db_table}:{self.attname}:{model_instance.pk}")


class SecretMixin:
    """凭证模型混入：新增时两步保存（INSERT 占位拿主键 → 加密 UPDATE）。"""

    SECRET_FIELDS: ClassVar[tuple[str, ...]] = ()

    def save(self, *args, **kwargs):
        if self.pk is None and self._state.adding and self.SECRET_FIELDS:
            plain = {f: getattr(self, f) for f in self.SECRET_FIELDS}
            for f in self.SECRET_FIELDS:
                setattr(self, f, "")                 # 占位
            super().save(*args, **kwargs)            # INSERT，拿到主键
            for f, v in plain.items():
                setattr(self, f, v)
            super().save(update_fields=list(self.SECRET_FIELDS))  # 加密后 UPDATE
            return
        super().save(*args, **kwargs)
