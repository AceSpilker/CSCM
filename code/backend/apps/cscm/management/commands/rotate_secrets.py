"""主密钥轮换：用当前生效的 kid 重新加密全部凭证字段（docs/security.html 主密钥管理 · rotate_secrets）。

流程：generate_master_key 追加新版本 → 执行本命令逐行解密再加密 → check_secrets 确认 → 移除旧版本。
执行前先用 --dry-run 预检；轮换操作写审计日志（应用日志 WARNING）。
"""
import logging

from django.core.management.base import BaseCommand

from apps.cscm.models import DnsProvider, NotificationChannel, SshCredential

logger = logging.getLogger("apps.cscm.rotate")


class Command(BaseCommand):
    help = "用当前主密钥重新加密全部凭证字段（主密钥轮换）"

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="只统计可解密的字段，不写库")

    def handle(self, *args, **options):
        from apps.common.crypto import load_master_keys

        dry = options["dry_run"]
        kid = next(iter(load_master_keys()), "—")
        total, failed = 0, []
        for model in (SshCredential, DnsProvider, NotificationChannel):
            for obj in model.all_objects.all():
                touched = False
                for f in model.SECRET_FIELDS:
                    try:
                        plain = getattr(obj, f)
                    except Exception as exc:  # noqa: BLE001
                        failed.append(f"{model._meta.db_table}#{obj.pk}.{f}: {exc}")
                        continue
                    if plain:
                        setattr(obj, f, plain)       # 清掉解密缓存，保存时以当前 kid 重新加密
                        touched = True
                        total += 1
                if touched and not dry:
                    obj.save(update_fields=list(model.SECRET_FIELDS) + ["update_time"])
        msg = f"{'预检' if dry else '轮换完成'}：{total} 个字段将/已使用 {kid} 重新加密，{len(failed)} 个失败"
        if failed:
            for f in failed:
                self.stdout.write(self.style.ERROR(f"✗ {f}"))
        if not dry:
            logger.warning("MASTER KEY ROTATION kid=%s fields=%s failed=%s", kid, total, len(failed))
        self.stdout.write(self.style.ERROR(msg) if failed else self.style.SUCCESS(msg))
        if failed:
            raise SystemExit(1)
