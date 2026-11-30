"""Certbot Deploy Hook 回调（docs/backend.html 管理命令）：续期成功后由 certbot 以
`manage.py certbot_deploy_hook --lineage $RENEWED_LINEAGE` 调用：重新解析证书、更新元数据、按需创建部署任务。"""
import logging
import os

from django.core.management.base import BaseCommand, CommandError

logger = logging.getLogger("apps.cscm.hook")


class Command(BaseCommand):
    help = "Certbot Deploy Hook：解析新证书、更新元数据、按需创建部署任务"

    def add_arguments(self, parser):
        parser.add_argument("--lineage", help="RENEWED_LINEAGE 目录名；缺省时读环境变量")

    def handle(self, *args, **options):
        from apps.cscm.models import Certificate
        from apps.cscm.services.cert_ops import refresh_after_renew

        lineage = options.get("lineage") or os.environ.get("RENEWED_LINEAGE", "")
        name = os.path.basename(lineage.rstrip("/")) if lineage else ""
        if not name:
            raise CommandError("缺少 --lineage 或环境变量 RENEWED_LINEAGE")
        cert = Certificate.all_objects.filter(lineage_name=name).first()
        if not cert:
            raise CommandError(f"lineage {name} 未在平台登记，忽略 Deploy Hook")
        if cert.status not in ("ACTIVE", "ERROR"):
            self.stdout.write(self.style.WARNING(f"证书 {name} 状态为 {cert.status}，跳过"))
            return
        meta = refresh_after_renew(cert, trigger="hook")
        self.stdout.write(self.style.SUCCESS(
            f"{name} 元数据已更新（到期 {meta['not_after']:%Y-%m-%d}）；auto_deploy={cert.auto_deploy}"))
