"""校验所有密文可解密、主密钥文件权限正确（docs/backend.html 管理命令 check_secrets；运维手动 / 启动自检）。

检查项：主密钥文件存在且权限 0600；全部 SecretMixin 模型的加密字段能用库中 kid 解密；密文不以明文形态落库。
退出码：0 全部通过 / 1 存在问题。
"""
import os
import stat

from django.core.management.base import BaseCommand

from apps.common.crypto import _CIPHER_PREFIX, load_master_keys, master_key_path
from apps.cscm.models import DnsProvider, NotificationChannel, SshCredential


class Command(BaseCommand):
    help = "校验所有密文可解密、主密钥文件权限正确"

    def handle(self, *args, **options):
        problems = []
        path = master_key_path()
        if not path.exists():
            problems.append(f"主密钥文件不存在：{path}")
        else:
            mode = stat.S_IMODE(os.stat(path).st_mode)
            if mode & 0o077:
                problems.append(f"主密钥文件权限应为 0600，当前 {oct(mode)}")
            try:
                kids = list(load_master_keys().keys())
                self.stdout.write(f"主密钥版本：{','.join(kids)}（加密使用 {kids[0] if kids else '—'}）")
            except Exception as exc:  # noqa: BLE001
                problems.append(f"主密钥文件无法解析：{exc}")

        checked = 0
        for model, fields in ((SshCredential, SshCredential.SECRET_FIELDS), (DnsProvider, DnsProvider.SECRET_FIELDS),
                              (NotificationChannel, NotificationChannel.SECRET_FIELDS)):
            for obj in model.all_objects.all():
                for f in fields:
                    raw = obj.__dict__.get(f) or ""
                    if not raw:
                        continue
                    checked += 1
                    if not raw.startswith(_CIPHER_PREFIX):
                        problems.append(f"{model._meta.db_table}#{obj.pk}.{f} 不是密文形态（疑似明文落库）")
                        continue
                    try:
                        getattr(obj, f)
                    except Exception as exc:  # noqa: BLE001
                        problems.append(f"{model._meta.db_table}#{obj.pk}.{f} 解密失败：{exc}")
        self.stdout.write(f"已检查 {checked} 个加密字段")
        if problems:
            for p in problems:
                self.stdout.write(self.style.ERROR(f"✗ {p}"))
            raise SystemExit(1)
        self.stdout.write(self.style.SUCCESS("✓ 全部密文可解密，主密钥权限正确"))
