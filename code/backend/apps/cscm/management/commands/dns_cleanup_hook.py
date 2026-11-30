"""Certbot manual-cleanup-hook：验证结束后删除 _acme-challenge TXT（docs/workflows 策略 B）。"""
import os

from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Certbot manual cleanup hook：删除 _acme-challenge TXT"

    def handle(self, *args, **options):
        from apps.cscm.models import DnsProvider
        from apps.cscm.services import dns_hooks

        pid = os.environ.get("CSCM_DNS_PROVIDER_ID")
        provider = DnsProvider.objects.filter(id=pid).first() if pid else None
        if not provider:
            raise CommandError("缺少环境变量 CSCM_DNS_PROVIDER_ID 或服务商不存在")
        domains = [d for d in (os.environ.get("CERTBOT_ALL_DOMAINS") or "").split() if d] or [os.environ.get("CERTBOT_DOMAIN", "")]
        validation = os.environ.get("CERTBOT_VALIDATION", "")
        removed = dns_hooks.cleanup(provider, [d for d in domains if d], validation)
        for name in removed:
            self.stdout.write(f"TXT 已删除：{name}")
