"""Certbot manual-auth-hook（docs/workflows DNS-01 验证流程 策略 B）。

由 certbot 以环境变量 CERTBOT_DOMAIN / CERTBOT_VALIDATION / CERTBOT_ALL_DOMAINS 调用；
通过 CSCM_DNS_PROVIDER_ID（写入续期配置）定位服务商，调用平台适配器为全部待验证域名创建 TXT，
并只等待一次传播。退出码非 0 即验证失败。
"""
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
    help = "Certbot manual auth hook：为全部待验证域名创建 _acme-challenge TXT"

    def handle(self, *args, **options):
        from apps.cscm.models import DnsProvider
        from apps.cscm.services import dns_hooks

        pid = os.environ.get("CSCM_DNS_PROVIDER_ID") or _provider_from_map()
        if not pid:
            raise CommandError("缺少环境变量 CSCM_DNS_PROVIDER_ID（应写入 Certbot 续期配置）")
        provider = DnsProvider.objects.filter(id=pid).first()
        if not provider:
            raise CommandError(f"DNS 服务商 #{pid} 不存在")
        domains = [d for d in (os.environ.get("CERTBOT_ALL_DOMAINS") or "").split() if d]
        if not domains and os.environ.get("CERTBOT_DOMAIN"):
            domains = [os.environ["CERTBOT_DOMAIN"]]
        validation = os.environ.get("CERTBOT_VALIDATION", "")
        created = dns_hooks.auth(provider, domains, validation)
        for name in created:
            self.stdout.write(f"TXT 已创建：{name}")
