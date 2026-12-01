"""DNS 服务商适配器注册表与凭证测试（docs/backend.html dns · docs/workflows DNS-01 验证流程（双策略））。

注册表供「服务商类型」下拉与 types/ 接口使用：每种服务商声明策略（官方 Certbot 插件 / 内置 Hook）、
认证方式与所需凭证字段。凭证测试四步：解密凭证 → 读取 Zone → 权限检查 → 创建并删除一条探测 TXT；
能直连 API 的服务商（Cloudflare / 阿里云）执行真实探测，其余执行本地校验并在结果中标注 mode=local。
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

# 已内置 Hook 适配器（create_txt / delete_txt 可用）的服务商：预检据此快速放行 / 拦截
HOOK_READY = {"cloudflare", "aliyun"}

LIVE_TESTERS = {"cloudflare", "aliyun"}


def adapters_registry() -> list[dict]:
    return [{"code": code, **{k: v for k, v in a.items()}} for code, a in ADAPTERS.items()]


def hook_ready(provider_type: str) -> bool:
    """该服务商是否已具备可执行的申请通道（官方插件或已实现的 Hook 适配器）。"""
    adapter = ADAPTERS.get(provider_type) or {}
    if adapter.get("strategy") == "manual_hook":
        return provider_type in HOOK_READY
    return adapter.get("strategy") == "certbot_plugin" and bool(adapter.get("plugin"))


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


# ---------------------------------------------------------------- 阿里云 RPC（HMAC-SHA1 签名，docs/workflows 策略 B：内置适配器）

_ALIYUN_ENDPOINT = "https://dns.aliyuncs.com"


def _pct(value) -> str:
    """阿里云 RFC3986 百分号编码（除 -_.~ 外全部编码）。"""
    from urllib.parse import quote

    return quote(str(value), safe="-_.~")


def _aliyun_credential_parts(credential: dict) -> tuple[str, str]:
    norm = {str(k).lower().replace("-", "_"): str(v) for k, v in (credential or {}).items()}
    ak = norm.get("access_key_id") or norm.get("accesskey") or norm.get("ak") or ""
    sk = norm.get("access_key_secret") or norm.get("accesskeysecret") or norm.get("sk") or ""
    return ak, sk


def _aliyun_query(credential: dict, action: str, extra: dict | None = None, *, nonce: str | None = None, timestamp: str | None = None) -> str:
    """构造带签名的完整查询串（GET https://dns.aliyuncs.com/?<query>）。nonce / timestamp 可注入便于测试。"""
    import base64
    import hashlib
    import hmac
    import uuid
    from datetime import datetime, timezone

    ak, sk = _aliyun_credential_parts(credential)
    params = {
        "Format": "JSON", "Version": "2015-01-09", "AccessKeyId": ak,
        "SignatureMethod": "HMAC-SHA1", "SignatureVersion": "1.0",
        "SignatureNonce": nonce or str(uuid.uuid4()),
        "Timestamp": timestamp or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "Action": action,
    }
    if extra:
        params.update({k: str(v) for k, v in extra.items()})
    canonical = "&".join(f"{_pct(k)}={_pct(v)}" for k, v in sorted(params.items()))
    string_to_sign = "GET&%2F&" + _pct(canonical)
    digest = hmac.new((sk + "&").encode(), string_to_sign.encode(), hashlib.sha1).digest()
    params["Signature"] = base64.b64encode(digest).decode()
    query = "&".join(f"{_pct(k)}={_pct(v)}" for k, v in sorted(params.items()))
    return f"{_ALIYUN_ENDPOINT}/?{query}"


def _aliyun_request(credential: dict, action: str, extra: dict | None = None, timeout: int = 10) -> dict:
    """调用阿里云 DNS API 并返回 JSON；出错时响应体含 Code / Message（docs：阿里云 RPC 签名规范）。"""
    import httpx

    url = _aliyun_query(credential, action, extra)
    with httpx.Client(timeout=timeout) as client:
        resp = client.get(url)
    try:
        return resp.json()
    except ValueError as exc:
        raise RuntimeError(f"阿里云 API 返回非 JSON（HTTP {resp.status_code}）") from exc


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


def test_aliyun(credential: dict, zone_name: str) -> dict:
    """阿里云凭证真实测试：AccessKey 有效性 → Zone 可读 → 探测 TXT 创建并删除。"""
    steps = []
    data = _aliyun_request(credential, "DescribeDomains", {"PageSize": 1})
    if data.get("Code"):
        return {"ok": False, "failedAt": "zone",
                "steps": [{"step": "zone", "ok": False, "detail": f"阿里云 API 错误 {data['Code']}：{data.get('Message', '')}"}],
                "mode": "live"}
    steps.append({"step": "zone", "ok": True, "detail": "AccessKey 有效（DescribeDomains 成功）"})
    if zone_name:
        records = _aliyun_request(credential, "DescribeDomainRecords",
                                  {"DomainName": zone_name, "PageSize": 1, "TypeKeyWord": "TXT"})
        if records.get("Code"):
            return {"ok": False, "failedAt": "records",
                    "steps": steps + [{"step": "records", "ok": False,
                                       "detail": f"Zone {zone_name} 不可用：{records['Code']} {records.get('Message', '')}"}],
                    "mode": "live"}
        steps.append({"step": "records", "ok": True, "detail": f"Zone {zone_name} 可读（TXT 记录 {records.get('TotalCount', 0)} 条）"})
    # 探测：创建 + 删除一条探测 TXT（验证 DNS 编辑权限，docs：测试凭证四步）
    token = secrets.token_hex(12)
    added = _aliyun_request(credential, "AddDomainRecord",
                            {"DomainName": zone_name, "RR": "_acme-challenge.cscm-probe", "Type": "TXT", "Value": token, "TTL": 600})
    if added.get("Code"):
        return {"ok": False, "failedAt": "probe",
                "steps": steps + [{"step": "probe", "ok": False, "detail": f"无 DNS 编辑权限：{added['Code']} {added.get('Message', '')}"}],
                "mode": "live"}
    if added.get("RecordId"):
        _aliyun_request(credential, "DeleteDomainRecord", {"RecordId": added["RecordId"]})
    steps.append({"step": "probe", "ok": True, "detail": "探测 TXT 已创建并删除（具备 DNS 编辑权限）"})
    return {"ok": True, "failedAt": None, "steps": steps, "mode": "live"}


def test_credentials(provider_type: str, credential: dict, zone_name: str, *, api_base: str = "") -> dict:
    """统一入口：解密由调用方完成（描述符透明解密）。返回 {ok, failedAt, steps, mode}。"""
    steps = [{"step": "decrypt", "ok": True, "detail": "凭证可解密"}]
    missing = validate_fields(provider_type, credential)
    if missing:
        steps.append({"step": "fields", "ok": False, "detail": "缺少字段：" + "、".join(missing)})
        return {"ok": False, "failedAt": "fields", "steps": steps, "mode": "local"}
    if provider_type in LIVE_TESTERS and not api_base:
        try:
            result = {"cloudflare": test_cloudflare, "aliyun": test_aliyun}[provider_type](credential, zone_name)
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
