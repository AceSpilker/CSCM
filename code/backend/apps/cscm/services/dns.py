"""DNS 适配器（docs/backend.html dns）：官方 Certbot 插件的凭证文件写入。

把服务商凭证写成 Certbot 要求的 INI 临时文件（0600，Certbot 配置目录 .incoming/ 下），
命令结束后立即删除；明文只在写入瞬间存在，不落日志。Hook 模式（manual_hook）在阶段 3+。
"""
import json
import os
import stat
from pathlib import Path

from django.conf import settings

from apps.cscm.models import DnsProvider

# 服务商类型 → certbot 插件名
PLUGINS = {
    "cloudflare": "dns-cloudflare",
    "dnspod": "dns-dnspod",
    "aliyun": "dns-aliyun",
    "huaweicloud": "dns-huaweicloud",
}

# INI 字段 → 凭证 JSON 里允许的键（大小写 / 驼峰宽容匹配）
INI_FIELDS: dict[str, dict[str, list[str]]] = {
    "cloudflare": {"dns_cloudflare_api_token": ["dns_cloudflare_api_token", "apiToken", "api_token", "token"]},
    "dnspod": {"dns_dnspod_api_token": ["dns_dnspod_api_token", "apiToken", "api_token", "token"]},
    "aliyun": {
        "dns_aliyun_access_key": ["dns_aliyun_access_key", "accessKey", "access_key", "ak"],
        "dns_aliyun_secret_key": ["dns_aliyun_secret_key", "secretKey", "secret_key", "sk"],
    },
    "huaweicloud": {
        "dns_huaweicloud_access_key_id": ["dns_huaweicloud_access_key_id", "accessKey", "access_key", "ak"],
        "dns_huaweicloud_secret_access_key": ["dns_huaweicloud_secret_access_key", "secretKey", "secret_key", "sk"],
    },
}


def config_dir() -> Path:
    raw = os.environ.get("CSCM_CERTBOT_CONFIG_DIR", "./var/certbot/config")
    path = Path(raw)
    if not path.is_absolute():
        path = Path(settings.BASE_DIR) / path
    (path / ".incoming").mkdir(parents=True, exist_ok=True)
    return path


def decrypt_credential(p: DnsProvider) -> dict:
    """读凭证 JSON。EncryptedTextField 描述符已按 AAD 透明解密（篡改 / 挪行会抛 ValueError）。"""
    try:
        return json.loads(p.credential_ciphertext)
    except json.JSONDecodeError as exc:
        raise ValueError(f"凭证 JSON 非法：{exc}") from exc


def write_plugin_ini(p: DnsProvider) -> tuple[str, str, callable]:
    """写插件凭证 INI → (ini 路径, 插件名, 清理函数)。缺字段抛 ValueError。"""
    plugin = PLUGINS.get(p.provider_type)
    if not plugin:
        raise ValueError(f"服务商类型 {p.provider_type} 暂无官方 Certbot 插件适配")
    secret = decrypt_credential(p)
    fields = INI_FIELDS[p.provider_type]
    lines = []
    missing = []
    for field, aliases in fields.items():
        value = next((secret[a] for a in aliases if secret.get(a)), "")
        if not value:
            missing.append(field)
        lines.append(f"{field}={value}")
    if missing:
        raise ValueError(f"凭证缺少字段：{', '.join(missing)}（需要键之一：{fields[missing[0]]}）")
    path = config_dir() / ".incoming" / f"credentials-{p.id}-{os.getpid()}.ini"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        path.chmod(stat.S_IRUSR | stat.S_IWUSR)      # 0600
    except OSError:
        pass

    def cleanup():
        try:
            path.unlink()
        except OSError:
            pass

    return str(path), plugin, cleanup


def json_dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False)
