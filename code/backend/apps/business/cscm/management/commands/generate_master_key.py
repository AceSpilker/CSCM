"""生成 / 轮换凭证加密主密钥（docs/security.html 主密钥管理）。

- 文件路径取 CSCM_MASTER_KEY_FILE（默认 backend/var/keys/master.key）；
- 内容逗号分隔的多版本 "kid:base64url(32字节)"，第一个用于加密，全部可用于解密；
- 已存在时在开头追加新版本 k<N+1>（供 rotate_secrets 轮换流程使用），不覆盖旧版本；
- 文件权限 0600；主密钥丢失 = 库内凭证不可恢复，必须离线备份。
"""
import base64
import os

from django.core.management.base import BaseCommand

from apps.business.cscm.crypto import load_master_keys, master_key_path


class Command(BaseCommand):
    help = "生成（或追加新版本）凭证加密主密钥"

    def add_arguments(self, parser):
        parser.add_argument("--show-kid", action="store_true", help="仅输出现有版本号")

    def handle(self, *args, **options):
        path = master_key_path()
        if options["show_kid"]:
            if not path.exists():
                self.stdout.write("（主密钥尚未生成）")
                return
            self.stdout.write(f"{path} → {','.join(load_master_keys().keys())}")
            return

        if path.exists():
            existing = list(load_master_keys().keys())
            kid = f"k{len(existing) + 1}"
            line_new = f"{kid}:" + self._new_key_b64()
            old_text = path.read_text(encoding="utf-8").strip()
            path.write_text(line_new + "," + old_text + "\n", encoding="utf-8")
            self.stdout.write(self.style.WARNING(
                f"已追加新版本 {kid}（加密改用 {kid}，旧版本 {','.join(existing)} 仍可解密）。"
                "轮换需再执行 rotate_secrets 并确认无解密失败后移除旧版本。"))
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("k1:" + self._new_key_b64() + "\n", encoding="utf-8")
            self.stdout.write(self.style.SUCCESS(f"已生成主密钥 {path}（版本 k1）"))
        path.chmod(0o600)
        self.stdout.write(self.style.WARNING(
            "提醒：主密钥丢失 = 库内凭证不可恢复，请立即做独立的离线备份。"))

    @staticmethod
    def _new_key_b64() -> str:
        return base64.urlsafe_b64encode(os.urandom(32)).decode()
