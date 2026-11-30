"""DNS 服务商适配器注册表与凭证测试（docs/backend.html dns · docs/workflows DNS-01 验证流程（双策略））。

注册表供「服务商类型」下拉与 types/ 接口使用：每种服务商声明策略（官方 Certbot 插件 / 内置 Hook）、
认证方式与所需凭证字段。凭证测试四步：解密凭证 → 读取 Zone → 权限检查 → 创建并删除一条探测 TXT；
能直连 API 的服务商（Cloudflare）执行真实探测，其余执行本地校验并在结果中标注 mode=local。
"""
import json
import secrets

ADAPTERS: dict[str, dict] = {
    "cloudflare": {"name": "Cloudflare", "strategy": "certbot_plugin", "plugin": "dns-cloudflare", "authType": "token",
                   "fields": [{"key": "api_token", "label": "API Token", "secret": True, "aliases": ["token"]}],
                   "doc": "Token 需具备 Zone:DNS:Edit 权限"},
    "route53": {"name": "AWS Route 53", "strategy": "certbot_plugin", "plugin": "dns-route53", "authType": "ak_sk",
                "fields": [{"key": "aws_access_key_id", "label": "Access Key ID"}, {"key": "aws_secret_access_key", "label": "Secret Access Key", "secret": True}]},
    "google": {"name": "Google Cloud DNS", "strategy": "certbot_plugin", "plugin": "dns-google", "authType": "service_account",
               "fields": [{"key": "gcloud_service_account_json", "label": "Service Account JSON", "secret": True}]},
    "digitalocean": {"name": "DigitalOcean", "strategy": "certbot_plugin", "plugin": "dns-digitalocean", "authType": "token",
                     "fields": [{"key": "digitalocean_token", "label": "API Token", "secret": True}]},
    "linode": {"name": "Linode", "strategy": "certbot_plugin", "plugin": "dns-linode", "authType": "token",
               "fields": [{"key": "linode_key", "label": "API Key", "secret": True}]},
    "rfc2136": {"name": "RFC 2136（TSIG）", "strategy": "certbot_plugin", "plugin": "dns-rfc2136", "authType": "tsig",
                "fields": [{"key": "rfc2136_server", "label": "DNS 服务器"}, {"key": "rfc2136_name", "label": "TSIG 名称"},
                           {"key": "rfc2136_secret", "label": "TSIG 密钥", "secret": True}, {"key": "rfc2136_algorithm", "label": "算法"}]},
    "aliyun": {"name": "阿里云 DNS", "strategy": "manual_hook", "plugin": None, "authType": "ak_sk",
               "fields": [{"key": "access_key_id", "label": "AccessKey ID"}, {"key": "access_key_secret", "label": "AccessKey Secret", "secret": True}]},
    "dnspod": {"name": "DNSPod（腾讯云）", "strategy": "manual_hook", "plugin": None, "authType": "token",
               "fields": [{"key": "secret_id", "label": "SecretId"}, {"key": "secret_key", "label": "SecretKey", "secret": True}]},
    "huaweicloud": {"name": "华为云 DNS", "strategy": "manual_hook", "plugin": None, "authType": "ak_sk",
                    "fields": [{"key": "access_key_id", "label": "Access Key ID"}, {"key": "access_key_secret", "label": "Access Key Secret", "secret": True}]},
}

LIVE_TESTERS = {"cloudflare"}


def adapters_registry() -> list[dict]:
    return [{"code": code, **{k: v for k, v in a.items()}} for code, a in ADAPTERS.items()]


def validate_fields(provider_type: str, credential: dict) -> list[str]:
    """本地校验：必填凭证字段是否齐全（键名大小写 / 驼峰宽容）。"""
    adapter = ADAPTERS.get(provider_type)
    if not adapter:
        return [f"未注册的服务商类型：{provider_type}"]
    norm = {str(k).lower().replace("-", "_"): v for k, v in (credential or {}).items()}
    missing = []
    for f in adapter["fields"]:
        key = f["key"].lower()
        camel = "".join(w if i == 0 else w.capitalize() for i, w in enumerate(key.split("_")))
        aliases = [key, camel.lower(), camel] + [str(x).lower() for x in f.get("aliases", [])]
        if not any(norm.get(x) for x in aliases):
            missing.append(f["label"])
    return missing


def _cf_request(token: str, method: str, path: str, body=None, timeout: int = 10):
    import httpx

    with httpx.Client(base_url="https://api.cloudflare.com/client/v4", timeout=timeout,
                      headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"}) as c:
        r = c.request(method, path, json=body)
        return r.status_code, r.json()


def test_cloudflare(credential: dict, zone_name: str) -> dict:
    """Cloudflare 真实探测：读取 Zone → 权限检查（创建探测 TXT）→ 删除。任一步失败即返回失败。"""
    token = next((credential[k] for k in ("api_token", "apiToken", "token") if credential.get(k)), "")
    if not token:
        return {"ok": False, "failedAt": "decrypt", "detail": "缺少 API Token"}
    steps = []
    status, data = _cf_request(token, "GET", f"/zones?name={zone_name}")
    zones = (data or {}).get("result") or []
    if status != 200 or not zones or not data.get("success"):
        steps.append({"step": "zone", "ok": False, "detail": f"读取 Zone 失败：HTTP {status} {((data or {}).get('errors') or '')}"})
        return {"ok": False, "failedAt": "zone", "steps": steps, "mode": "live"}
    zone_id = zones[0]["id"]
    steps.append({"step": "zone", "ok": True, "detail": f"Zone {zones[0].get('name')} 可访问"})
    probe_name = f"_cscm-probe-{secrets.token_hex(4)}.{zone_name}"
    status, data = _cf_request(token, "POST", f"/zones/{zone_id}/dns_records",
                               {"type": "TXT", "name": probe_name, "content": "cscm-credential-probe", "ttl": 60})
    if status != 200 or not data.get("success"):
        steps.append({"step": "permission", "ok": False, "detail": f"无权创建记录（HTTP {status}）：{((data or {}).get('errors') or '')}"})
        return {"ok": False, "failedAt": "permission", "steps": steps, "mode": "live"}
    record_id = data["result"]["id"]
    steps.append({"step": "permission", "ok": True, "detail": "已创建探测 TXT 记录"})
    status, _ = _cf_request(token, "DELETE", f"/zones/{zone_id}/dns_records/{record_id}")
    steps.append({"step": "txt", "ok": status == 200, "detail": "探测记录已删除" if status == 200 else f"删除探测记录失败（HTTP {status}）"})
    return {"ok": status == 200, "failedAt": None if status == 200 else "txt", "steps": steps, "mode": "live"}


def test_credentials(provider_type: str, credential: dict, zone_name: str, *, api_base: str = "") -> dict:
    """统一入口：解密由调用方完成（描述符透明解密）。返回 {ok, failedAt, steps, mode}。"""
    steps = [{"step": "decrypt", "ok": True, "detail": "凭证可解密"}]
    missing = validate_fields(provider_type, credential)
    if missing:
        steps.append({"step": "fields", "ok": False, "detail": "缺少字段：" + "、".join(missing)})
        return {"ok": False, "failedAt": "fields", "steps": steps, "mode": "local"}
    if provider_type in LIVE_TESTERS and not api_base:
        try:
            result = {"cloudflare": test_cloudflare}[provider_type](credential, zone_name)
        except Exception as exc:  # noqa: BLE001 网络 / 超时
            result = {"ok": False, "failedAt": "zone", "steps": [{"step": "zone", "ok": False, "detail": f"连接服务商 API 失败：{exc}"}], "mode": "live"}
        return {"ok": result["ok"], "failedAt": result["failedAt"], "steps": steps + result["steps"], "mode": result["mode"]}
    steps.append({"step": "local", "ok": True, "detail": "字段齐全（该服务商尚未接入在线探测，申请 / 续期时由 Certbot 插件或 Hook 验证）"})
    return {"ok": True, "failedAt": None, "steps": steps, "mode": "local"}


def zone_covers(zone_name: str, domain: str) -> bool:
    """域名是否位于该 Zone（docs/api.html test-domain：校验某域名是否位于该账号的 Zone）。"""
    zone = (zone_name or "").strip().lower().rstrip(".")
    name = (domain or "").strip().lower().rstrip(".")
    return bool(zone) and (name == zone or name.endswith("." + zone))


def dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False)
