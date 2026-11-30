"""证书申请编排（docs/workflows.html 申请流程 8 步）：预检 + Certbot 执行 + 元数据落库。

预检（同步，供向导第 3 步）：域名格式 / 未被有效证书覆盖（3004，域名行锁内校验）/
服务器有效且未禁用 / DNS 服务商凭证状态 / Zone 归属。
执行（Celery 任务内）：写凭证 INI → certbot certonly → x509 解析 → 建 Certificate +
CertificateDomain → SUCCESS。全程私钥不入库（在 Certbot lineage 目录）。
"""
from django.db import transaction
from django.utils import timezone

from apps.cscm.errors import DOMAIN_ALREADY_COVERED, err
from apps.cscm.models import Certificate, CertificateDomain, DnsProvider, Domain, SslTask, Server
from apps.cscm.services import dns as dns_svc
from apps.cscm.services import x509 as x509_svc
from apps.cscm.services.certbot import build_issue_command, lineage_dir, run


def precheck(*, domain_names: list[str], server_id, dns_provider_id, environment: str) -> dict:
    """申请前预检（同步接口，docs/modules.html：实时预检）。返回 {checks: [{item, ok, detail}]}。"""
    checks = []

    def add(item, ok_flag, detail=""):
        checks.append({"item": item, "ok": bool(ok_flag), "detail": detail})

    names = [n.strip().lower() for n in domain_names if n.strip()]
    add("域名格式", bool(names) and all("." in n and " " not in n for n in names),
        "、".join(names) or "未填写")

    server = Server.objects.filter(id=server_id).first()
    add("目标服务器", bool(server and server.status == "ENABLED"),
        server.server_name if server else "服务器不存在或已禁用")

    provider = DnsProvider.objects.filter(id=dns_provider_id).first()
    add("DNS 服务商", bool(provider and provider.status == "ENABLED"),
        f"{provider.provider_name}（{provider.zone_name}）" if provider else "服务商不存在或已禁用")
    if provider:
        zones_ok = all(n == provider.zone_name or n.endswith("." + provider.zone_name) for n in names)
        add("Zone 归属", zones_ok, f"须属于 {provider.zone_name}")
        add("服务商凭证", provider.credential_status in ("VALID", "UNKNOWN"),
            {"VALID": "凭证有效", "UNKNOWN": "凭证未检测（建议先测试）"}.get(provider.credential_status, "凭证异常，请先测试"))

    add("环境", environment in ("staging", "production"),
        "Staging（开发默认）" if environment == "staging" else "Production（需授权）")
    if environment == "production":
        add("Production 授权", False, "生产签发需经授权并二次确认（docs：§22.3）")

    if names:
        from apps.cscm.models import CertificateDomain as _CD

        taken = []
        for name in names:
            domain_ids = list(Domain.objects.filter(domain_name=name).values_list("id", flat=True))
            cert_ids = list(_CD.objects.filter(domain_id__in=domain_ids).values_list("certificate_id", flat=True))
            occupied = Certificate.objects.filter(id__in=cert_ids).exclude(status="ARCHIVED").exists()
            if occupied:
                taken.append(name)
        add("域名未被占用", not taken, ("已被覆盖：" + "、".join(taken)) if taken else "全部可用")
    return {"checks": checks, "ok": all(c["ok"] for c in checks)}


def next_lineage_name(primary: str) -> str:
    """lineage 名 = 主域名（Certbot --cert-name 与 lineage 目录一一对应）。"""
    return primary


def issue(task: SslTask):
    """执行申请（Celery 任务内调用，docs/workflows.html 步骤序列）。"""
    params = task.params or {}
    names = [n.strip().lower() for n in params.get("domains", []) if n.strip()]
    server = Server.objects.filter(id=params.get("serverId")).first()
    provider = DnsProvider.objects.filter(id=params.get("dnsProviderId")).first()
    environment = params.get("environment") or "staging"

    from apps.cscm.tasks.framework import append_log

    def log(msg, level="INFO"):
        append_log(task.id, msg, level=level)

    # ---- 1-2 预检（任务内复核，防止提交后状态变化）
    pre = precheck(domain_names=names, server_id=server.id if server else None,
                   dns_provider_id=provider.id if provider else None, environment=environment)
    if not pre["ok"]:
        bad = "；".join(c["item"] + "：" + c["detail"] for c in pre["checks"] if not c["ok"])
        raise ValueError(f"预检未通过：{bad}")
    log(f"预检通过：{', '.join(names)} → {server.server_name}（{environment}）")

    # ---- 3 写 DNS 凭证临时文件（0600，用后即删）
    ini_path, plugin, cleanup = dns_svc.write_plugin_ini(provider)
    try:
        log(f"DNS 凭证已写入临时 INI（{provider.provider_type} → {plugin}）")

        # ---- 4 构建 certbot 命令并执行
        from apps.system.models import Config

        acme_email = Config.objects.filter(key="cert.acme.email").first()
        email = params.get("acmeEmail") or (acme_email.value if acme_email else "") or None
        cmd = build_issue_command(
            domains=names, cert_name=names[0], email=email,
            staging=(environment == "staging"), dns_plugin=plugin, ini_path=ini_path,
            propagation_seconds=provider.propagation_seconds or 60)
        log("执行 certbot：" + " ".join(cmd[:2]) + " …（参数已脱敏）")
        code, output = run(cmd, on_line=lambda line: log("  " + line[:200]))
        if code != 0:
            tail = "\n".join(output.splitlines()[-8:])
            raise ValueError(f"certbot 退出码 {code}，输出末段：\n{tail}")
        log("certbot 执行成功")

        # ---- 5 解析证书（certbot 输出 fullchain 路径；live/<name>/cert.pem 为叶证书）
        cert_pem = (lineage_dir(names[0]) / "cert.pem").read_text()
        meta = x509_svc.parse_pem(cert_pem)
        log(f"证书解析：CN={meta['subject_cn']} SAN={len(meta['domains'])} 个 · "
            f"到期 {meta['not_after']:%Y-%m-%d} · {meta['key_type']}")

        # ---- 6 落库（域名行锁内校验唯一，docs/database.html）
        with transaction.atomic():
            for name in meta["domains"]:
                domain_row = Domain.objects.filter(domain_name=name).first()
                if domain_row is not None:
                    locked = Domain.objects.select_for_update().filter(id=domain_row.id).first()
                    occupied = (CertificateDomain.objects
                                .filter(domain_id=locked.id)
                                .exclude(certificate__status="ARCHIVED").exists())
                    if occupied:
                        raise err(*DOMAIN_ALREADY_COVERED, data={"domain": name})
            now = timezone.now()
            display = (params.get("certificateName") or "").strip() or f"{names[0]}（{'Staging' if environment == 'staging' else 'Production'}）"
            cert = Certificate(
                certificate_name=display[:128],
                lineage_name=names[0], primary_domain=meta["primary_domain"],
                server_id=server.id, acme_environment=environment,
                issuer=meta["issuer"], serial_number=meta["serial"],
                fingerprint_sha256=meta["fingerprint"], key_type=meta["key_type"],
                signature_algorithm=meta.get("signature_algorithm", ""),
                not_before=meta["not_before"], not_after=meta["not_after"],
                status="ACTIVE", expiry_level="NORMAL",
                acme_email=email or "",
                auto_renew=params.get("autoRenew", True) is not False,
                auto_deploy=params.get("autoDeploy", True) is not False,
            )
            cert.save()
            primary = meta["primary_domain"]
            for name in meta["domains"]:
                domain_row = Domain.objects.filter(domain_name=name).first()
                if domain_row is None:
                    log(f"SAN {name} 未登记为平台域名，跳过关联（仅记录在证书详情）", level="WARN")
                    continue
                CertificateDomain.objects.create(
                    certificate_id=cert.id, domain_id=domain_row.id, is_primary=(name == primary))
            log(f"证书已入库：{cert.certificate_name}（id={cert.id}）")

        return {"certificateId": cert.id, "notAfter": meta["not_after"].strftime("%Y-%m-%d")}
    finally:
        cleanup()
