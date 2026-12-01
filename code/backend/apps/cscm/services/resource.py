"""资源管理领域服务（docs/backend.html 领域服务 + database.html 唯一键与逻辑删除规则）。

不感知 HTTP；View 只做参数校验并调用本层。关联完整性、唯一键改写都在这里。
"""
import json
import re

from django.db import transaction
from django.utils import timezone

from apps.common.response import lt

from apps.cscm.errors import HAS_RELATIONS, err
from apps.cscm.models import Certificate, CertificateDomain, Deployment, Domain, DnsProvider, SshCredential, Server
from apps.common.models import fill_audit_user


def normalize_domain(name: str) -> str:
    """域名归一化（docs/modules.html 域名管理）：去首尾空白与末尾点、转小写、非 ASCII 标签转 Punycode。"""
    name = (name or "").strip().rstrip(".").lower()
    if name.isascii():
        return name
    try:
        return name.encode("idna").decode("ascii")
    except UnicodeError:
        return name


def _release_unique(instance, field: str):
    """逻辑删除时把唯一业务键改写为 原值__del__<id>（超出列长截断原值），释放原值。

    注意必须显式 save：mark_deleted 的 update_fields 不含业务键。
    """
    value = getattr(instance, field)
    suffix = f"__del__{instance.pk}"
    max_len = instance._meta.get_field(field).max_length or 255
    if len(value) + len(suffix) > max_len:
        value = value[: max_len - len(suffix)]
    setattr(instance, field, value + suffix)
    instance.save(update_fields=[field])


# ------------------------------------------------------------------ 服务器
def server_delete(server: Server, user_id=None):
    """删除前检查关联域名 / 证书 / 进行中的部署任务（docs：存在任一关联即阻止并列出数量）。"""
    domains = Domain.objects.filter(server_id=server.id).count()
    certs = Certificate.objects.filter(server_id=server.id).exclude(status="ARCHIVED").count()
    deployments = Deployment.objects.filter(
        server_id=server.id, deploy_status__in=("PENDING", "RUNNING")).count()
    if domains or certs or deployments:
        raise err(*HAS_RELATIONS, data={"domains": domains, "certificates": certs, "deployments": deployments})
    with transaction.atomic():
        _release_unique(server, "server_name")
        server.mark_deleted(user_id)


def server_payload(s: Server, counts: dict | None = None) -> dict:
    return {
        "id": s.id, "serverName": s.server_name, "host": s.host, "sshPort": s.ssh_port,
        "sshUsername": s.ssh_username, "credentialId": s.credential_id,
        "osType": s.os_type, "nginxPath": s.nginx_path, "nginxReloadMethod": s.nginx_reload_method,
        "sslBasePath": s.ssl_base_path, "httpsPort": s.https_port, "status": s.status,
        "sshStatus": s.ssh_status, "nginxStatus": s.nginx_status, "nginxVersion": s.nginx_version,
        "sshLatencyMs": s.ssh_latency_ms,
        "diskUsedGb": s.disk_used_gb, "diskTotalGb": s.disk_total_gb,
        "dirPermStatus": s.dir_perm_status, "lastCheckTime": lt(s.last_check_time).strftime("%Y-%m-%d %H:%M:%S") if s.last_check_time else None,
        "remark": s.remark,
        "hostKeyFingerprint": s.host_key_fingerprint, "hostKeyType": s.host_key_type,
        "domainCount": counts["domain"][s.id] if counts else Domain.objects.filter(server_id=s.id).count(),
        "certCount": counts["cert"][s.id] if counts else Certificate.objects.filter(server_id=s.id).exclude(status="ARCHIVED").count(),
        "createTime": lt(s.create_time).strftime("%Y-%m-%d %H:%M:%S"),
    }


# ------------------------------------------------------------------ SSH 凭证
def credential_payload(c: SshCredential) -> dict:
    """凭证永不回显明文（docs/security.html）：只回指纹与末 4 位掩码摘要。"""
    return {
        "id": c.id, "credentialName": c.credential_name, "keyType": c.key_type,
        "publicKeyFingerprint": c.public_key_fingerprint,
        "privateKeyMasked": "****" + c.public_key_fingerprint[-4:],
        "hasPassphrase": bool(c.passphrase_ciphertext),
        "keyVersion": c.private_key_version,
        "lastUsedTime": lt(c.last_used_time).strftime("%Y-%m-%d %H:%M:%S") if c.last_used_time else None,
        "serverCount": Server.objects.filter(credential_id=c.id, del_flag=False).count(),
        "remark": c.remark, "createTime": lt(c.create_time).strftime("%Y-%m-%d %H:%M:%S"),
    }


def credential_delete(c: SshCredential, user_id=None):
    if Server.objects.filter(credential_id=c.id, del_flag=False).exists():
        raise err(*HAS_RELATIONS, message="凭证已被服务器引用，无法删除")
    with transaction.atomic():
        _release_unique(c, "credential_name")
        c.mark_deleted(user_id)


# ------------------------------------------------------------------ 域名
def domain_delete(domain: Domain, user_id=None):
    """删除前检查是否已被有效证书覆盖（docs：已覆盖则阻止并提示先处理证书）。"""
    cert_ids = CertificateDomain.objects.filter(domain_id=domain.id).values_list("certificate_id", flat=True)
    covered = Certificate.objects.filter(id__in=list(cert_ids),
                                         status__in=("PENDING", "ACTIVE", "ERROR")).count()
    if covered:
        raise err(*HAS_RELATIONS, message="域名已被证书覆盖，请先处理证书", data={"certificates": covered})
    with transaction.atomic():
        _release_unique(domain, "domain_name")
        domain.mark_deleted(user_id)


def domain_payload(d: Domain, server=None, provider=None, cert=None) -> dict:
    """域名（列表批量传入 server / provider / cert，避免逐行查询）。"""
    if cert is None and not getattr(d, "_cert_loaded", False):
        cid = CertificateDomain.objects.filter(domain_id=d.id).values_list("certificate_id", flat=True).first()
        cert = Certificate.objects.filter(id=cid).first() if cid else None
    if server is None and d.server_id:
        server = Server.all_objects.filter(id=d.server_id).first()
    if provider is None and d.dns_provider_id:
        provider = DnsProvider.all_objects.filter(id=d.dns_provider_id).first()
    return {
        "id": d.id, "domainName": d.domain_name, "serverId": d.server_id,
        "serverName": server.server_name if server else "—",
        "serverHost": f"{server.host}:{server.ssh_port}" if server else "—",
        "dnsProviderId": d.dns_provider_id,
        "providerName": provider.provider_name if provider else "—",
        "providerType": provider.provider_type if provider else "",
        "validationType": d.validation_type,
        "recordType": d.record_type or "A", "recordValue": d.record_value or "—",
        "dnsCheckStatus": d.dns_check_status or "UNKNOWN",
        "lastDnsCheckTime": lt(d.last_dns_check_time).strftime("%Y-%m-%d %H:%M:%S") if d.last_dns_check_time else None,
        "status": d.status, "remark": d.remark,
        "certId": cert.id if cert else None, "certName": cert.certificate_name if cert else None,
        "certLevel": (cert.expiry_level or "PENDING") if cert else None,
        "createTime": lt(d.create_time).strftime("%Y-%m-%d %H:%M:%S"),
    }


# ------------------------------------------------------------------ DNS 服务商
def provider_delete(p: DnsProvider, user_id=None):
    if Domain.objects.filter(dns_provider_id=p.id).exists():
        raise err(*HAS_RELATIONS, message="DNS 服务商已关联域名，无法删除", data={"domains": Domain.objects.filter(dns_provider_id=p.id).count()})
    with transaction.atomic():
        _release_unique(p, "provider_name")
        p.mark_deleted(user_id)


def provider_payload(p: DnsProvider, domain_count: int | None = None) -> dict:
    return {
        "domainCount": domain_count if domain_count is not None else Domain.objects.filter(dns_provider_id=p.id).count(),
        "id": p.id, "providerName": p.provider_name, "providerType": p.provider_type,
        "strategy": p.strategy, "certbotPlugin": p.certbot_plugin, "zoneName": p.zone_name,
        "authType": p.auth_type, "credentialStatus": p.credential_status,
        "credentialMasked": provider_secret_masked(p),
        "credentialVersion": p.credential_version or "v1",
        "credentialExpiresAt": lt(p.credential_expires_at).strftime("%Y-%m-%d") if p.credential_expires_at else None,
        "credentialRotatedAt": lt(p.credential_rotated_at).strftime("%Y-%m-%d %H:%M:%S") if p.credential_rotated_at else None,
        "propagationSeconds": p.propagation_seconds, "apiBaseUrl": p.api_base_url,
        "status": p.status, "remark": p.remark,
        "lastCheckTime": lt(p.last_check_time).strftime("%Y-%m-%d %H:%M:%S") if p.last_check_time else None,
        "createTime": lt(p.create_time).strftime("%Y-%m-%d %H:%M:%S"),
    }


def provider_secret_masked(p: DnsProvider) -> str:
    """凭证掩码：明文主密钥字段的末 4 位（docs/security.html：只返回 secret_masked，不回显明文）。"""
    try:
        from apps.cscm.services.dns_adapters import ADAPTERS

        cred = json.loads(p.credential_ciphertext)
        adapter = ADAPTERS.get(p.provider_type)
        keys = [f["key"] for f in adapter["fields"] if f.get("secret")] if adapter else []
        value = next((str(cred[k]) for k in list(cred) if any(k.lower().replace("-", "_") == x for x in keys)), "") if keys else ""
        if not value:
            value = next((str(v) for v in cred.values() if isinstance(v, str) and v), "")
        return "****" + value[-4:] if value else "—"
    except Exception:  # noqa: BLE001 解密失败 → 掩码不可得
        return "—"


def provider_touch_status(p: DnsProvider, status: str):
    """凭证测试 / 轮换后回写状态与时间（真实 DNS API 调用在阶段 2 dns 适配器接入）。"""
    p.credential_status = status
    if status == "VALID":
        p.last_check_time = timezone.now()
    fill_audit_user(p, None)
    p.save(update_fields=["credential_status", "last_check_time", "update_time"])


DOMAIN_NAME_RE = re.compile(r"^(?!-)[A-Za-z0-9-]{1,63}(?<!-)(\.[A-Za-z0-9-]{1,63})+$")
