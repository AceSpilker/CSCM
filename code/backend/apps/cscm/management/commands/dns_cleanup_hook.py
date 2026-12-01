"""Certbot manual-cleanup-hook：验证结束后删除 _acme-challenge TXT（docs/workflows 策略 B）。"""
import os

from django.core.management.base import BaseCommand, CommandError


def _provider_from_map() -> str:
    """续期场景：certbot renew 不会注入 CSCM_DNS_PROVIDER_ID，按 CERTBOT_ALL_DOMAINS 查 provider-map.json。"""
    import json
    from pathlib import Path

    from django.conf import settings

    hooks_dir = Path(os.environ.get("CSCM_HOOKS_DIR", "./var/hooks"))
    if not hooks_dir.is_absolute():
        hooks_dir = Path(settings.BASE_DIR) / hooks_dir
    mapping_file = hooks_dir / "provider-map.json"
    if not mapping_file.exists():
        return ""
    try:
        mapping = json.loads(mapping_file.read_text())
    except Exception:  # noqa: BLE001
        return ""
    domains = [d for d in (os.environ.get("CERTBOT_ALL_DOMAINS") or os.environ.get("CERTBOT_DOMAIN") or "").split() if d]
    for d in domains:
        if d in mapping:
            return str(mapping[d])
    return ""


class Command(BaseCommand):
    help = "Certbot manual cleanup hook：删除 _acme-challenge TXT"

    def handle(self, *args, **options):
        from apps.cscm.models import DnsProvider
        from apps.cscm.services import dns_hooks

        pid = os.environ.get("CSCM_DNS_PROVIDER_ID") or _provider_from_map()
        provider = DnsProvider.objects.filter(id=pid).first() if pid else None
        if not provider:
            raise CommandError("缺少环境变量 CSCM_DNS_PROVIDER_ID 或服务商不存在")
        domains = [d for d in (os.environ.get("CERTBOT_ALL_DOMAINS") or "").split() if d] or [os.environ.get("CERTBOT_DOMAIN", "")]
        validation = os.environ.get("CERTBOT_VALIDATION", "")
        removed = dns_hooks.cleanup(provider, [d for d in domains if d], validation)
        for name in removed:
            self.stdout.write(f"TXT 已删除：{name}")
