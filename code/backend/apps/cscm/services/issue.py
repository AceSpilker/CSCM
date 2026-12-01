"""证书申请编排（docs/workflows.html 申请流程 8 步）：预检 + Certbot 执行 + 元数据落库。

预检（同步，供向导第 3 步）：域名格式 / 未被有效证书覆盖（3004，域名行锁内校验）/
服务器有效且未禁用 / DNS 服务商凭证状态 / Zone 归属。
执行（Celery 任务内）：写凭证 INI → certbot certonly → x509 解析 → 建 Certificate +
CertificateDomain → SUCCESS。全程私钥不入库（在 Certbot lineage 目录）。
"""
import os

from django.db import transaction
from django.utils import timezone

from apps.cscm.errors import DOMAIN_ALREADY_COVERED, err
from apps.cscm.models import Certificate, CertificateDomain, DnsProvider, Domain, SslTask, Server
from apps.cscm.services import dns as dns_svc
from apps.cscm.services import x509 as x509_svc
from apps.cscm.services.certbot import build_issue_command, build_manual_issue_command, lineage_dir, run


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
        # 签发通道（docs/workflows DNS-01 双策略）：官方插件型需内置插件，Hook 型需已实现的适配器
        from apps.cscm.services.dns_adapters import ADAPTERS, hook_ready

        if hook_ready(provider.provider_type):
            add("签发通道", True, "官方插件" if ADAPTERS.get(provider.provider_type, {}).get("strategy") == "certbot_plugin" else "内置 Hook 适配器")
        else:
            add("签发通道", False, f"{ADAPTERS.get(provider.provider_type, {}).get('name', provider.provider_type)} 的申请适配尚未内置（当前支持 Cloudflare / 阿里云）")

    add("环境", environment in ("staging", "production"),
        "Staging（开发默认）" if environment == "staging" else "Production（需授权）")
    if environment == "production":
        # docs §22.3：生产签发 = 管理员授权（cert.acme.production_authorized）+ 提交时二次确认（apply 的 confirmProduction）
        from apps.system.models import Config

        authorized = (Config.objects.filter(key="cert.acme.production_authorized")
                      .values_list("value", flat=True).first() or "").strip().lower() == "true"
        add("Production 授权", authorized,
            "已授权（系统配置 cert.acme.production_authorized=true）" if authorized
            else "未授权：请管理员在 系统配置 中将 cert.acme.production_authorized 设为 true")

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


def _ensure_dns_hooks() -> tuple:
    """策略 B：确保 dns-auth / dns-cleanup Hook 脚本已发布到 CSCM_HOOKS_DIR（缺失时自愈发布）。"""
    import os
    from pathlib import Path

    from django.conf import settings
    from django.core.management import call_command

    hooks_dir = Path(os.environ.get("CSCM_HOOKS_DIR", "./var/hooks"))
    if not hooks_dir.is_absolute():
        hooks_dir = Path(settings.BASE_DIR) / hooks_dir
    auth_hook, cleanup_hook = hooks_dir / "dns-auth.py", hooks_dir / "dns-cleanup.py"
    if not (auth_hook.exists() and cleanup_hook.exists()):
        call_command("install_hooks")
    if not (auth_hook.exists() and cleanup_hook.exists()):
        raise ValueError(f"Hook 脚本缺失且自动发布失败：{hooks_dir}")
    return hooks_dir, auth_hook, cleanup_hook


def _record_provider_map(hooks_dir, domain_names: list[str], provider_id: int) -> None:
    """把 lineage / 域名 → 服务商 ID 写入 provider-map.json：续期时 Hook 不依赖任务环境即可定位服务商。"""
    import json

    path = hooks_dir / "provider-map.json"
    try:
        mapping = json.loads(path.read_text()) if path.exists() else {}
    except Exception:  # noqa: BLE001 损坏则重建
        mapping = {}
    for n in domain_names:
        mapping[n] = provider_id
    path.write_text(json.dumps(mapping, ensure_ascii=False, indent=1), encoding="utf-8")


def _sync_certificate_domains(cert: Certificate, domain_names: list[str], primary: str, log) -> None:
    """同步证书 ↔ 域名关联：软删行复活（all_objects 命中后置 del_flag=0），避免唯一键 1062；未再关联的软删/有效行清理。"""
    keep_ids = []
    for name in domain_names:
        domain_row = Domain.objects.filter(domain_name=name).first()
        if domain_row is None:
            log(f"SAN {name} 未登记为平台域名，跳过关联（仅记录在证书详情）", level="WARN")
            continue
        is_primary = name == primary
        cd = CertificateDomain.all_objects.filter(certificate_id=cert.id, domain_id=domain_row.id).first()
        if cd is None:
            cd = CertificateDomain(certificate_id=cert.id, domain_id=domain_row.id)
        cd.is_primary, cd.del_flag = is_primary, False
        cd.save()
        keep_ids.append(cd.id)
    (CertificateDomain.objects.filter(certificate_id=cert.id)
     .exclude(id__in=keep_ids).delete())


def domain_occupied(domain_id: int, exclude_cert_id: int | None = None) -> bool:
    """域名是否已被未归档证书覆盖（docs/database.html：CertificateDomain.certificate_id 为普通 ID 字段，
    不能用关联式查询；占用的证书 = CertificateDomain → Certificate 状态非 ARCHIVED）。
    exclude_cert_id：同 lineage 重签时排除证书自身，避免「被自己占用」。"""
    archived = Certificate.objects.filter(status="ARCHIVED").values("id")
    qs = (CertificateDomain.objects
          .filter(domain_id=domain_id)
          .exclude(certificate_id__in=archived))
    if exclude_cert_id:
        qs = qs.exclude(certificate_id=exclude_cert_id)
    return qs.exists()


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

    # ---- 3 DNS-01 通道：官方插件（策略 A）写凭证 INI；内置 Hook（策略 B）走 manual + 平台 Hook 脚本
    from apps.cscm.services.dns_adapters import ADAPTERS, hook_ready

    from apps.system.models import Config

    acme_email = Config.objects.filter(key="cert.acme.email").first()
    email = params.get("acmeEmail") or (acme_email.value if acme_email else "") or None

    strategy = ADAPTERS.get(provider.provider_type, {}).get("strategy")
    cleanup = lambda: None  # noqa: E731  两类通道各自的资源清理
    # 同 lineage 重签（换环境 Staging → Production / 人工强制）：certbot 对已有 lineage 默认直接跳过，
    # 必须 --force-renewal（docs/workflows 手动续期与强制续期：生产限速由预检与向导确认提示）
    existing = Certificate.all_objects.filter(lineage_name=names[0]).first()
    force = bool(params.get("forceRenewal")) or bool(existing and existing.acme_environment != environment)
    if strategy == "manual_hook":
        # ---- 策略 B（docs/workflows）：certbot --manual + dns-auth/dns-cleanup Hook（阿里云内置适配器）
        if not hook_ready(provider.provider_type):
            raise ValueError(f"{provider.provider_type} 的 Hook 适配器尚未实现（当前支持 Cloudflare / 阿里云）")
        hooks_dir, auth_hook, cleanup_hook = _ensure_dns_hooks()
        _record_provider_map(hooks_dir, names, provider.id)   # 续期时 Hook 按域名自查服务商，不依赖任务环境
        cmd = build_manual_issue_command(
            domains=names, cert_name=names[0], email=email, staging=(environment == "staging"),
            auth_hook=str(auth_hook), cleanup_hook=str(cleanup_hook), force_renewal=force)
        # subprocess 的 env 是整体替换：必须继承当前进程环境（Hook 里的 manage.py 需要全部 Django/DB 配置）
        extra_env = {**os.environ, "CSCM_DNS_PROVIDER_ID": str(provider.id)}
        log(f"DNS-01 走内置 Hook 适配器（{provider.provider_type}）：certbot --manual + dns-auth/dns-cleanup")
    else:
        # ---- 策略 A：官方 Certbot 插件，凭证写 0600 临时 INI（用后即删）
        ini_path, plugin, cleanup = dns_svc.write_plugin_ini(provider)
        cmd = build_issue_command(
            domains=names, cert_name=names[0], email=email,
            staging=(environment == "staging"), dns_plugin=plugin, ini_path=ini_path,
            propagation_seconds=provider.propagation_seconds or 60, force_renewal=force)
        extra_env = None
        log(f"DNS 凭证已写入临时 INI（{provider.provider_type} → {plugin}）")
    try:
        # ---- 4 执行 certbot
        log("执行 certbot：" + " ".join(cmd[:2]) + " …（参数已脱敏）")
        code, output = run(cmd, on_line=lambda line: log("  " + line[:200]), env=extra_env)
        if code != 0:
            tail = "\n".join(output.splitlines()[-8:])
            raise ValueError(f"certbot 退出码 {code}，输出末段：\n{tail}")
        log("certbot 执行成功")
        if "Certificate not yet due for renewal" in output or "Certificate not yet due" in output:
            # 未带 --force-renewal 且 lineage 有效：certbot 直接跳过（docs/workflows：未到续期窗口 → SKIPPED）
            append_log(task.id, "lineage 已存在且未到续期窗口，certbot 跳过签发（换环境重签请使用强制续期或重新申请并选目标环境）", level="WARN")
            from apps.cscm.tasks.jobs import _finish   # 延迟导入避免 services ↔ tasks 循环依赖

            _finish(task, True, final_status="SKIPPED", summary="未到续期窗口，certbot 跳过签发（已有有效证书）")
            return {"certificateId": (Certificate.all_objects.filter(lineage_name=names[0]).first() or Certificate()).id,
                    "notAfter": "", "skipped": True}

        # ---- 5 解析证书（certbot 输出 fullchain 路径；live/<name>/cert.pem 为叶证书）
        cert_pem = (lineage_dir(names[0]) / "cert.pem").read_text()
        meta = x509_svc.parse_pem(cert_pem)
        log(f"证书解析：CN={meta['subject_cn']} SAN={len(meta['domains'])} 个 · "
            f"到期 {meta['not_after']:%Y-%m-%d} · {meta['key_type']}")

        # ---- 6 落库（域名行锁内校验唯一，docs/database.html）；同 lineage 重签时更新既有记录而非插入
        with transaction.atomic():
            for name in meta["domains"]:
                domain_row = Domain.objects.filter(domain_name=name).first()
                if domain_row is not None:
                    locked = Domain.objects.select_for_update().filter(id=domain_row.id).first()
                    if domain_occupied(locked.id, exclude_cert_id=existing.id):
                        raise err(*DOMAIN_ALREADY_COVERED, data={"domain": name})
            now = timezone.now()
            display = (params.get("certificateName") or "").strip() or f"{names[0]}（{'Staging' if environment == 'staging' else 'Production'}）"
            cert = existing   # lineage 唯一：重签 = 更新同一行（换环境 / 元数据刷新），否则新建
            if cert is None:
                cert = Certificate(lineage_name=names[0])
            cert.certificate_name = display[:128]
            cert.primary_domain = meta["primary_domain"]
            cert.server_id = server.id
            cert.acme_environment = environment
            cert.issuer = meta["issuer"]
            cert.serial_number = meta["serial"]
            cert.fingerprint_sha256 = meta["fingerprint"]
            cert.key_type = meta["key_type"]
            cert.signature_algorithm = meta.get("signature_algorithm", "")
            cert.not_before, cert.not_after = meta["not_before"], meta["not_after"]
            cert.status, cert.expiry_level = "ACTIVE", "NORMAL"
            cert.error_message = ""
            cert.acme_email = email or cert.acme_email or ""
            cert.auto_renew = params.get("autoRenew", True) is not False
            cert.auto_deploy = params.get("autoDeploy", True) is not False
            cert.save()
            primary = meta["primary_domain"]
            _sync_certificate_domains(cert, meta["domains"], meta["primary_domain"], log)
            log(f"证书已入库：{cert.certificate_name}（id={cert.id}，{environment}）")

        return {"certificateId": cert.id, "notAfter": meta["not_after"].strftime("%Y-%m-%d")}
    finally:
        cleanup()
