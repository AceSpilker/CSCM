"""DNS Hook 适配层（docs/workflows DNS-01 验证流程 · 策略 B）：供 dns_auth_hook / dns_cleanup_hook 管理命令调用。

接口对齐 docs/backend.html DnsProviderAdapter：create_txt / delete_txt / list_txt / wait_propagation。
官方插件型服务商由 Certbot 插件自行完成，不走本模块；Hook 型服务商（阿里云 / DNSPod / 华为云）中
阿里云已按官方 RPC 签名规范实现，其余先给出明确的未实现提示（预检会提前拦截，见 issue.precheck）。
"""
import secrets

from apps.cscm.services.dns_adapters import ADAPTERS, _aliyun_request, validate_fields

TXT_PREFIX = "_acme-challenge."


def _credentials(provider) -> dict:
    import json

    return json.loads(provider.credential_ciphertext or "{}")


def _aliyun_rr(zone: str, fqdn: str) -> str:
    """把 _acme-challenge.<域名> 拆成阿里云的 RR + DomainName（Zone）。"""
    return fqdn[: -len("." + zone)] if fqdn.endswith("." + zone) else fqdn


def create_txt(provider, name: str, value: str, ttl: int = 120) -> bool:
    """创建一条 TXT 记录。返回是否成功；未实现的服务商抛 NotImplementedError。"""
    cred = _credentials(provider)
    if provider.provider_type == "cloudflare":
        from apps.cscm.services.dns_adapters import _cf_request

        token = cred.get("api_token") or cred.get("apiToken") or cred.get("token")
        status, zones = _cf_request(token, "GET", f"/zones?name={provider.zone_name}")
        if status != 200 or not zones.get("result"):
            raise RuntimeError(f"读取 Zone 失败：HTTP {status}")
        zone_id = zones["result"][0]["id"]
        status, data = _cf_request(token, "POST", f"/zones/{zone_id}/dns_records",
                                   {"type": "TXT", "name": name, "content": value, "ttl": ttl})
        if status != 200 or not data.get("success"):
            raise RuntimeError(f"创建 TXT 失败：HTTP {status} {data.get('errors')}")
        return True
    if provider.provider_type == "aliyun":
        # 阿里云免费版 TXT 最小 TTL 600s（QuotaExceeded.TTL），验证记录用后即删，取下限即可
        data = _aliyun_request(cred, "AddDomainRecord",
                               {"DomainName": provider.zone_name, "RR": _aliyun_rr(provider.zone_name, name),
                                "Type": "TXT", "Value": value, "TTL": max(int(ttl or 120), 600)})
        if data.get("Code"):
            raise RuntimeError(f"阿里云创建 TXT 失败：{data['Code']} {data.get('Message', '')}")
        return True
    raise NotImplementedError(
        f"服务商类型 {provider.provider_type} 的 Hook 适配器尚未实现"
        f"（{ADAPTERS.get(provider.provider_type, {}).get('name', '')}）；预检已拦截，请改用 Cloudflare / 阿里云")


def delete_txt(provider, name: str, value: str) -> bool:
    cred = _credentials(provider)
    if provider.provider_type == "cloudflare":
        from apps.cscm.services.dns_adapters import _cf_request

        token = cred.get("api_token") or cred.get("apiToken") or cred.get("token")
        status, zones = _cf_request(token, "GET", f"/zones?name={provider.zone_name}")
        if status != 200 or not zones.get("result"):
            return False
        zone_id = zones["result"][0]["id"]
        status, data = _cf_request(token, "GET", f"/zones/{zone_id}/dns_records?type=TXT&name={name}")
        for rec in (data.get("result") or []):
            if rec.get("content", "").strip('"') == value:
                _cf_request(token, "DELETE", f"/zones/{zone_id}/dns_records/{rec['id']}")
        return True
    if provider.provider_type == "aliyun":
        data = _aliyun_request(cred, "DescribeDomainRecords",
                               {"DomainName": provider.zone_name, "RRKeyWord": _aliyun_rr(provider.zone_name, name),
                                "TypeKeyWord": "TXT", "PageSize": 20})
        for rec in ((data.get("DomainRecords") or {}).get("Record") or []):
            if str(rec.get("Value", "")).strip('"') == value and rec.get("RecordId"):
                _aliyun_request(cred, "DeleteDomainRecord", {"RecordId": rec["RecordId"]})
        return True
    raise NotImplementedError(f"服务商类型 {provider.provider_type} 的 Hook 适配器尚未实现")


def list_txt(provider, name: str) -> list:
    import dns.resolver

    try:
        return [str(r).strip('"') for r in dns.resolver.resolve(name, "TXT")]
    except Exception:  # noqa: BLE001 NXDOMAIN / 无记录
        return []


def wait_propagation(provider, names: list, timeout: int | None = None) -> bool:
    """轮询权威 NS 直到全部 TXT 可见，或达到服务商配置的传播等待秒数。"""
    import time

    deadline = time.monotonic() + (timeout or provider.propagation_seconds or 60)
    pending = set(names)
    while pending and time.monotonic() < deadline:
        for n in list(pending):
            if list_txt(provider, n):
                pending.discard(n)
        if pending:
            time.sleep(5)
    return not pending


def auth(provider, domains: list, validation: str) -> list:
    """manual-auth-hook：为全部待验证域名一次性创建 TXT（多域名证书只等待一次传播）。

    certbot 会按域名逐个调用本 Hook（每次都带 CERTBOT_ALL_DOMAINS），重复调用时先查已有记录，
    避免创建重复 TXT（幂等，docs/workflows 并发与幂等）。
    """
    missing = validate_fields(provider.provider_type, _credentials(provider))
    if missing:
        raise RuntimeError(f"凭证缺少字段：{'、'.join(missing)}")
    names = [TXT_PREFIX + d for d in domains]
    for n in names:
        if validation not in list_txt(provider, n):
            create_txt(provider, n, validation, ttl=120)
    ok = wait_propagation(provider, names)
    if not ok:
        raise RuntimeError(f"DNS 传播等待超时（{provider.propagation_seconds}s）：{', '.join(names)}")
    return names


def cleanup(provider, domains: list, validation: str) -> list:
    """manual-cleanup-hook：删除本次验证创建的 TXT（失败不抛，记录即可）。"""
    import logging

    removed = []
    for d in domains:
        try:
            if delete_txt(provider, TXT_PREFIX + d, validation):
                removed.append(TXT_PREFIX + d)
        except Exception as exc:  # noqa: BLE001 清理失败不影响验证结果
            logging.getLogger("apps.cscm.dns").warning("cleanup txt failed %s: %s", d, exc)
    return removed


def probe_value() -> str:
    return secrets.token_hex(16)
