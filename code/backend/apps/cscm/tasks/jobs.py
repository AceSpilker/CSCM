"""Celery 任务实现（docs/backend.html 任务清单）。阶段 1：SERVER_CHECK / NGINX_CHECK。

每个任务：置 RUNNING → 执行 → SUCCESS / FAILED 回写；可重试错误按退避重试，
不可重试错误直接失败（重试上限见 TASK_TYPES，docs：失败任务不无限重试）。
"""
import logging

from celery import current_app, shared_task
from django.utils import timezone

from apps.common.response import lt


from apps.common.locks import LockBusy
from apps.cscm.models import Server, SslTask
from apps.cscm.services.ssh import check_server
from apps.cscm.tasks.framework import append_log

logger = logging.getLogger("apps.cscm.task")

FINAL = ("SUCCESS", "FAILED", "SKIPPED", "CANCELLED")


def _load(task_id: int) -> SslTask:
    """领取任务：仅 PENDING / QUEUED / RETRYING 可进入 RUNNING（原子更新）。
    终态、已取消或已被其他 Worker 领取（reconcile 重投 / 重复投递）时返回 None，保证任务幂等不重复执行。"""
    now = timezone.now()
    claimed = SslTask.objects.filter(id=task_id, task_status__in=("PENDING", "QUEUED", "RETRYING")).update(
        task_status="RUNNING", start_time=now, progress=0, current_step="", update_time=now)
    if not claimed:
        return None
    return SslTask.objects.filter(id=task_id).first()


LOCK_MAX_WAITS = 40       # 等锁最多 40 次 × 30s ≈ 20 分钟，超过判定失败（不无限等待）
LOCK_WAIT_SECONDS = 30


def _defer_for_lock(task: SslTask, exc) -> None:
    """并发锁被占用：任务回到 QUEUED 并在 30s 后重投（有上限），而不是直接失败。"""
    from apps.common.locks import LockBusy  # noqa: F401  类型说明

    waits = int((task.params or {}).get("lockWaits") or 0) + 1
    task.params = {**(task.params or {}), "lockWaits": waits}
    if waits >= LOCK_MAX_WAITS:
        append_log(task.id, f"等待并发锁超时（{waits} 次）：{exc}", level="ERROR")
        _finish(task, False, error=f"并发锁等待超时：{exc}", error_code="TASK.LOCK_TIMEOUT")
        return
    task.task_status = "QUEUED"
    task.save(update_fields=["task_status", "params", "update_time"])
    append_log(task.id, f"并发锁被占用（{exc.name}），{LOCK_WAIT_SECONDS}s 后第 {waits} 次重试", level="WARN")
    current_app.send_task(f"cscm.tasks.jobs.{task.task_type.lower()}", args=[task.id], queue=task.queue, countdown=LOCK_WAIT_SECONDS)


# 可重试任务 → 重投函数（失败任务不无限重试：上限见 TASK_TYPES，docs/api.html）
RETRYABLE_JOBS = {"SERVER_CHECK": "cscm.tasks.jobs.server_check", "NGINX_CHECK": "cscm.tasks.jobs.nginx_check",
                  "CERT_DEPLOY": "cscm.tasks.jobs.cert_deploy"}
# 不可重试错误：Host Key 指纹不符属安全问题，必须人工处理（docs/security.html 红线）
NON_RETRYABLE_CODES = {"SERVER.HOST_KEY_MISMATCH", "SSH.AUTH_FAILED", "SYS.NOT_FOUND"}


def _finish(task: SslTask, ok: bool, summary: str = "", error: str = "", error_code: str = "", final_status: str | None = None):
    """任务终态回写：ok=True → SUCCESS（或 final_status=SKIPPED）；ok=False → FAILED / RETRYING（见下）。"""
    task.end_time = timezone.now()
    task.duration_ms = int((task.end_time - task.start_time).total_seconds() * 1000) if task.start_time else None
    task.task_status = final_status if (ok and final_status in ("SUCCESS", "SKIPPED")) else ("SUCCESS" if ok else "FAILED")
    # 列为 NOT NULL DEFAULT ''：调用方传 None 时统一落为空串，避免 (1048, "Column cannot be null")
    task.result_summary = summary or ""
    task.error_message = error or ""
    task.error_code = error_code or ""
    can_retry = (not ok and task.task_type in RETRYABLE_JOBS
                 and task.retry_count < task.max_retry
                 and (error_code or "") not in NON_RETRYABLE_CODES)
    if can_retry:
        task.task_status = "RETRYING"
        task.retry_count += 1
    task.save(update_fields=["end_time", "duration_ms", "task_status", "result_summary",
                             "error_message", "error_code", "retry_count", "update_time"])
    if can_retry:
        # 退避：5 分钟 → 15 分钟 → 60 分钟（docs：递增等待）
        delays = [300, 900, 3600]
        countdown = delays[min(task.retry_count - 1, len(delays) - 1)]
        current_app.send_task(RETRYABLE_JOBS[task.task_type], args=[task.id],
                              countdown=countdown, queue=task.queue)
        append_log(task.id, f"第 {task.retry_count} 次重试已排程（{countdown}s 后）", level="WARN")


@shared_task(name="cscm.tasks.jobs.server_check")
def _server_check(task_id: int):
    task = _load(task_id)
    if not task:
        return
    try:
        server = Server.objects.filter(id=task.server_id).first()
        if not server:
            _finish(task, False, error="服务器不存在或已删除", error_code="SERVER.NOT_FOUND")
            return
        append_log(task.id, f"开始检测 {server.server_name}（{server.host}:{server.ssh_port}）", step="CONNECT")
        result = check_server(server)
        ok = result.get("ssh") == "ONLINE"
        append_log(task.id, f"检测结果：SSH {result.get('ssh')} {result.get('latencyMs') or ''} "
                            f"Nginx {result.get('nginx', 'UNKNOWN')} {result.get('nginxVersion', '')}",
                   level="INFO" if ok else "ERROR")
        if not ok:
            _finish(task, False, error=result.get("error", "SSH 无法连接"), error_code="SERVER.UNREACHABLE")
            return
        _finish(task, True, summary=f"在线 · Nginx {result.get('nginx')} · 磁盘 {result.get('disk', '—')} · 权限 {result.get('dirPerm', '—')}")
    except Exception as exc:  # noqa: BLE001
        logger.exception("server_check failed")
        append_log(task.id, f"任务异常：{exc}", level="ERROR")
        _finish(task, False, error=str(exc), error_code="SYS.INTERNAL")


@shared_task(name="cscm.tasks.jobs.cert_deploy")
def _cert_deploy(task_id: int):
    task = _load(task_id)
    if not task:
        return
    try:
        from apps.cscm.services.deploy import run_deploy

        append_log(task.id, "开始证书部署（11 步编排）", step="CONNECT")
        result = run_deploy(task)
        _finish(task, True, summary=f"部署成功 {result['deployNo']} → v{result['version']}")
        append_log(task.id, f"部署完成：{result['deployNo']}", level="SUCCESS")
    except LockBusy as exc:
        _defer_for_lock(task, exc)
    except ValueError as exc:
        append_log(task.id, f"部署失败：{str(exc)[:400]}", level="ERROR")
        _finish(task, False, error=str(exc)[:800],
                error_code="CERT.DEPLOY_FAILED")
    except Exception as exc:  # noqa: BLE001
        logger.exception("cert_deploy failed")
        append_log(task.id, f"部署异常：{str(exc)[:400]}", level="ERROR")
        _finish(task, False, error=str(exc)[:800], error_code="SYS.INTERNAL")


@shared_task(name="cscm.tasks.jobs.cert_rollback")
def _cert_rollback(task_id: int):
    task = _load(task_id)
    if not task:
        return
    try:
        from apps.cscm.services.deploy import run_rollback_task

        append_log(task.id, "开始版本回滚", step="ROLLBACK")
        result = run_rollback_task(task)
        _finish(task, True, summary=f"已回滚 {result['deployNo']} → v{result['version']}")
    except LockBusy as exc:
        _defer_for_lock(task, exc)
    except Exception as exc:  # noqa: BLE001
        logger.exception("cert_rollback failed")
        append_log(task.id, f"回滚失败：{str(exc)[:400]}", level="ERROR")
        _finish(task, False, error=str(exc)[:800], error_code="CERT.ROLLBACK_FAILED")


@shared_task(name="cscm.tasks.jobs.cert_issue")
def _cert_issue(task_id: int):
    task = _load(task_id)
    if not task:
        return
    try:
        from apps.cscm.services.issue import issue

        append_log(task.id, "开始证书申请（DNS-01）", step="PRECHECK")
        result = issue(task)
        if result.get("skipped"):
            _finish(task, True, final_status="SKIPPED", summary=result.get("summary") or "未到续期窗口，certbot 跳过签发")
        else:
            suffix = "（Staging 环境不对互联网信任）" if task.params.get("environment") != "production" else ""
            _finish(task, True, summary=f"签发成功，{result['notAfter']} 到期{suffix}", error_code="")
        append_log(task.id, f"申请完成：证书 id={result['certificateId']}", level="SUCCESS")
    except Exception as exc:  # noqa: BLE001 certbot 输出已进日志
        logger.exception("cert_issue failed")
        append_log(task.id, f"申请失败：{str(exc)[:400]}", level="ERROR")
        code = "CERT.DOMAIN_ALREADY_COVERED" if "DOMAIN_ALREADY_COVERED" in str(exc) or "已被覆盖" in str(exc) else "CERT.ISSUE_FAILED"
        _finish(task, False, error=str(exc)[:800], error_code=code)


@shared_task(name="cscm.tasks.jobs.nginx_check")
def _nginx_check(task_id: int):
    task = _load(task_id)
    if not task:
        return
    try:
        server = Server.objects.filter(id=task.server_id).first()
        if not server:
            _finish(task, False, error="服务器不存在或已删除", error_code="SERVER.NOT_FOUND")
            return
        append_log(task.id, f"执行 nginx -t（{server.server_name}）", step="NGINX_TEST")
        from apps.cscm.services.ssh import CMD_NGINX_TEST, run_command

        output = run_command(server, CMD_NGINX_TEST.format(nginx=server.nginx_path))
        ok = "syntax is ok" in output or "test is successful" in output
        append_log(task.id, output or "（无输出）", level="INFO" if ok else "ERROR", step="NGINX_TEST")
        server.nginx_status = "RUNNING" if ok else "STOPPED"
        server.last_check_time = timezone.now()
        server.save(update_fields=["nginx_status", "last_check_time", "update_time"])
        _finish(task, ok, summary="nginx 配置有效" if ok else "nginx 配置检查失败", error=None if ok else output,
                error_code=None if ok else "NGINX_CHECK_FAILED")
    except Exception as exc:  # noqa: BLE001
        logger.exception("nginx_check failed")
        _finish(task, False, error=str(exc), error_code="SYS.INTERNAL")


def _dns_probe(domain) -> tuple[str, str, list[str], str | None]:
    """单域名解析探测 → (状态 OK/WARN/FAIL, 记录类型, 解析地址列表, 说明)。与所属服务器地址比对。"""
    import ipaddress
    import socket as _socket

    try:
        infos = _socket.getaddrinfo(domain.domain_name, 443, _socket.AF_INET)
    except _socket.gaierror:
        # 域名不存在 / 无 A·CNAME 记录：给出业务可读的失败原因，而非系统级 errno 文案
        return "FAIL", "A", [], "域名无法解析：未找到 A / CNAME 记录"
    ips = sorted({i[4][0] for i in infos})
    if not ips:
        return "FAIL", "A", [], "无解析结果"
    server = Server.objects.filter(id=domain.server_id).first()
    rtype = "CNAME" if any(i[3] and i[3] != domain.domain_name for i in infos) else "A"
    note = None
    if server:
        try:
            ipaddress.ip_address(server.host)
            expected = {server.host}
        except ValueError:
            expected = {i[4][0] for i in _socket.getaddrinfo(server.host, 443, _socket.AF_INET)}
        if not expected & set(ips):
            note = f"解析 {', '.join(ips)} 与所属服务器 {', '.join(sorted(expected))} 不一致"
            return "WARN", rtype, ips, note
    return "OK", rtype, ips, note


@shared_task(name="cscm.tasks.jobs.dns_check")
def _dns_check(task_id: int):
    """域名解析检测（任务化，供域名管理「检测」按钮）：A / CNAME 查询 → 与所属服务器比对 → 服务商凭证状态。"""
    task = _load(task_id)
    if not task:
        return
    try:
        from apps.cscm.models import DnsProvider, Domain

        domain = Domain.objects.filter(id=task.domain_id).first()
        if not domain:
            _finish(task, False, error="域名不存在或已删除", error_code="SYS.NOT_FOUND")
            return
        append_log(task.id, f"查询 {domain.domain_name} 的 A / CNAME 记录", step="RESOLVE")
        status, rtype, ips, note = _dns_probe(domain)
        append_log(task.id, f"解析结果：{rtype} {'、'.join(ips) or '无'}" + (f"（{note}）" if note else ""), level="INFO" if status == "OK" else "WARN", step="RESOLVE")
        provider = DnsProvider.objects.filter(id=domain.dns_provider_id).first()
        if provider and provider.credential_status == "INVALID":
            status = "WARN"
            note = (note + "；" if note else "") + "DNS 服务商凭证已失效，请先轮换凭证"
            append_log(task.id, "DNS 服务商凭证已失效", level="ERROR", step="CREDENTIAL")
        else:
            append_log(task.id, f"DNS 服务商凭证：{provider.credential_status if provider else '—'}", step="CREDENTIAL")
        domain.dns_check_status, domain.record_type = status, rtype
        domain.record_value = ips[0] if ips else ""
        domain.last_dns_check_time = timezone.now()
        domain.save(update_fields=["dns_check_status", "record_type", "record_value", "last_dns_check_time", "update_time"])
        ok = status == "OK"
        if ok:
            _resolve_alerts("DNS_CHECK", "domain", domain.id)
        else:
            _alert("DNS_CHECK", "domain", domain.id, "WARN", f"{domain.domain_name} 解析异常", note or status)
        # 解析失败（无记录）属检测不通过 → 任务 FAILED；地址不一致（WARN）仍视为检测完成但结果异常
        _finish(task, status != "FAIL", summary="解析正常，可用于 DNS-01 验证" if ok else f"解析异常：{note}" if status != "FAIL" else "解析失败",
                error=None if ok else (note or "解析失败"), error_code=None if ok else ("DNS_CHECK_WARN" if status == "WARN" else "DNS_CHECK_FAILED"))
    except Exception as exc:  # noqa: BLE001
        logger.exception("dns_check failed")
        try:
            from apps.cscm.models import Domain

            d = Domain.objects.filter(id=task.domain_id).first()
            if d:
                d.dns_check_status, d.last_dns_check_time = "FAIL", timezone.now()
                d.save(update_fields=["dns_check_status", "last_dns_check_time", "update_time"])
        except Exception:  # noqa: BLE001
            pass
        _finish(task, False, error=str(exc)[:300], error_code="DNS_CHECK_FAILED")


@shared_task(name="cscm.tasks.jobs.cert_verify")
def _cert_verify(task_id: int):
    """证书有效性检测（任务化，供证书列表「检测」）：lineage 解析 → 指纹 / 有效期 → 私钥配对 → 线上指纹比对。"""
    task = _load(task_id)
    if not task:
        return
    try:
        from apps.cscm.models import Certificate, HealthCheck
        from apps.cscm.services.certbot import lineage_dir
        from apps.cscm.services.deploy import https_probe
        from apps.cscm.services.x509 import parse_pem

        cert = Certificate.objects.filter(id=task.certificate_id).first()
        if not cert:
            _finish(task, False, error="证书不存在或已删除", error_code="SYS.NOT_FOUND")
            return
        problems = []
        lineage = lineage_dir(cert.lineage_name)
        append_log(task.id, f"读取 Certbot lineage：{lineage}", step="LINEAGE")
        cert_path, key_path = lineage / "cert.pem", lineage / "privkey.pem"
        meta = None
        if cert_path.exists():
            meta = parse_pem(cert_path.read_text())
            append_log(task.id, f"解析证书：CN={meta['subject_cn']} · SAN {len(meta['domains'])} 个 · {meta['key_type']}", step="PARSE")
            if meta["fingerprint"] != cert.fingerprint_sha256:
                problems.append("证书文件指纹与中央库不一致（可能被人为替换）")
                append_log(task.id, "指纹比对：与中央库不一致", level="ERROR", step="FINGERPRINT")
            else:
                append_log(task.id, "指纹比对：与中央库一致", step="FINGERPRINT")
            if meta["not_after"] <= timezone.now():
                problems.append(f"证书已过期（{meta['not_after']:%Y-%m-%d}）")
                append_log(task.id, "有效期检查：已过期", level="ERROR", step="VALIDITY")
            else:
                append_log(task.id, f"有效期检查：{meta['not_before']:%Y-%m-%d} → {meta['not_after']:%Y-%m-%d}", step="VALIDITY")
        else:
            append_log(task.id, "lineage 中未找到 cert.pem（证书可能仍在申请中）", level="WARN", step="LINEAGE")
            problems.append("证书文件不存在")
        if cert_path.exists() and key_path.exists():
            try:
                from cryptography import x509 as _x509
                from cryptography.hazmat.primitives import serialization

                c_pub = _x509.load_pem_x509_certificate(cert_path.read_bytes()).public_key().public_bytes(
                    serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
                k = serialization.load_pem_private_key(key_path.read_bytes(), None)
                k_pub = k.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
                if c_pub == k_pub:
                    append_log(task.id, "证书与私钥公钥比对：匹配", step="PAIR")
                else:
                    problems.append("证书与私钥不匹配")
                    append_log(task.id, "证书与私钥公钥比对：不匹配", level="ERROR", step="PAIR")
            except Exception as exc:  # noqa: BLE001
                problems.append(f"私钥解析失败：{exc}")
                append_log(task.id, f"私钥解析失败：{exc}", level="ERROR", step="PAIR")
        if cert.deployed_version and cert.deployed_checksum:
            server = Server.objects.filter(id=cert.server_id).first()
            if server and server.ssh_status != "OFFLINE":
                try:
                    from apps.cscm.services.ssh import run_command

                    # 线上 fullchain+privkey 合并摘要（与部署记录 checksum_sha256 / deployed_checksum 同算法）→ 与最近一次部署值比对；
                    # 证书 DER 指纹与文件摘要不是同一口径，不能直接互比
                    remote = run_command(server, f"cd {server.ssl_base_path}/{cert.primary_domain}/current && cat fullchain.pem privkey.pem | sha256sum | cut -c1-64")
                    if remote.strip() and remote.strip() == cert.deployed_checksum.split(":")[0]:
                        append_log(task.id, "目标服务器文件指纹：与最近一次部署一致", step="REMOTE")
                    else:
                        problems.append("目标服务器证书文件与最近一次部署不一致（可能被人为替换）")
                        append_log(task.id, "目标服务器文件指纹：与最近一次部署不一致", level="ERROR", step="REMOTE")
                except Exception as exc:  # noqa: BLE001
                    append_log(task.id, f"目标服务器指纹读取失败：{str(exc)[:120]}", level="WARN", step="REMOTE")
        host_row = Server.objects.filter(id=cert.server_id).first()
        host = host_row.host if host_row else None
        probe = (https_probe(host, cert.primary_domain, cert.fingerprint_sha256,
                             connectivity_only=(cert.health_check_mode == "connectivity_only"),
                             port=host_row.https_port or 443) if host_row
                 else {"ok": False, "detail": "目标服务器不存在", "result": "FAIL"})
        ok, detail = probe["ok"], probe["detail"]
        append_log(task.id, f"HTTPS 在线检测（SNI {cert.primary_domain}）：{'通过' if ok else probe['result']} · {detail}", level="INFO" if ok else "ERROR", step="HTTPS")
        if not ok:
            problems.append(f"HTTPS 在线检测未通过：{detail}")
        HealthCheck.objects.create(certificate_id=cert.id, server_id=cert.server_id, task_id=task.id, domain_name=cert.primary_domain,
                                   check_type="cert_verify", result=probe["result"], fingerprint_match=probe["fingerprintMatch"],
                                   http_status=probe["httpStatus"], handshake_ms=probe["handshakeMs"], tls_ok=probe["tlsOk"],
                                   chain_valid=probe["chainValid"], served_fingerprint=probe["servedFingerprint"][:64],
                                   error_message="" if ok else detail, check_time=timezone.now())
        cert.last_verify_time = timezone.now()
        # docs/workflows 状态机：检测置 ERROR 的语义是「线上证书存在但检测失败」。证书从未部署（无线上证书）时，
        # HTTPS 不可达只是域名路由未就绪（如首次部署前），不应置 ERROR——否则部署与检测互相锁死。
        https_only_fail = bool(problems) and all(p.startswith("HTTPS 在线检测未通过") for p in problems)
        if problems and (cert.deployed_version or not https_only_fail):
            cert.status, cert.error_message = "ERROR", "；".join(problems)
            _alert("CERT_VERIFY", "certificate", cert.id, "CRITICAL", f"{cert.primary_domain} 证书检测异常", "；".join(problems))
        elif https_only_fail:
            _alert("CERT_VERIFY", "certificate", cert.id, "WARN", f"{cert.primary_domain} 尚未部署，线上暂不可达", "；".join(problems))
        else:
            _resolve_alerts("CERT_VERIFY", "certificate", cert.id)
            cert.error_message = ""
            # 检测通过：此前因检测结果置为 ERROR 的已签发证书恢复为 ACTIVE，否则后续检测会被跳过且状态无法自愈
            if cert.status == "ERROR" and cert.deployed_version:
                cert.status = "ACTIVE"
        cert.save(update_fields=["last_verify_time", "status", "error_message", "update_time"])
        _finish(task, not problems, summary="检测完成，证书有效" if not problems else "；".join(problems),
                error=None if not problems else "；".join(problems), error_code=None if not problems else "CERT_VERIFY_FAILED")
    except Exception as exc:  # noqa: BLE001
        logger.exception("cert_verify failed")
        _finish(task, False, error=str(exc)[:300], error_code="SYS.INTERNAL")


@shared_task(name="cscm.tasks.jobs.https_check")
def _https_check(task_id: int):
    """HTTPS 连通性检测（任务化，供证书操作菜单 / 监控页「立即检查」）：TLS 握手 + 指纹比对 → ssl_health_check。"""
    task = _load(task_id)
    if not task:
        return
    try:
        from apps.cscm.models import Certificate, HealthCheck, Server
        from apps.cscm.services.deploy import https_probe

        certs = list(Certificate.objects.filter(status="ACTIVE").exclude(deployed_version=""))
        if task.certificate_id:
            certs = [c for c in certs if c.id == task.certificate_id]
        passed = failed = 0
        for cert in certs:
            server = Server.objects.filter(id=cert.server_id).first()
            if not server:
                continue
            probe = https_probe(server.host, cert.primary_domain, cert.fingerprint_sha256,
                                connectivity_only=(cert.health_check_mode == "connectivity_only"),
                                port=server.https_port or 443)
            ok, detail, level = probe["ok"], probe["detail"], probe["result"]
            append_log(task.id, f"{cert.primary_domain}：{level} · {detail}", level="INFO" if ok else ("WARN" if level == "WARN" else "ERROR"), step="HTTPS")
            HealthCheck.objects.create(certificate_id=cert.id, server_id=server.id, task_id=task.id, domain_name=cert.primary_domain,
                                       check_type="https", result=level, fingerprint_match=probe["fingerprintMatch"],
                                       http_status=probe["httpStatus"], handshake_ms=probe["handshakeMs"], tls_ok=probe["tlsOk"],
                                       chain_valid=probe["chainValid"], served_fingerprint=probe["servedFingerprint"][:64],
                                       error_message="" if ok else detail, check_time=timezone.now())
            if ok:
                passed += 1
                _resolve_alerts("HTTPS_FAILED", "certificate", cert.id)
            elif level == "WARN":
                # 指纹不一致但可访问：CDN / 代理场景，按警告记录，不升级为 CRITICAL 告警（docs/modules.html 三级结果）
                failed += 1
                _alert("HTTPS_MISMATCH", "certificate", cert.id, "WARN", f"{cert.primary_domain} 线上证书指纹不一致", detail)
            else:
                failed += 1
                _alert("HTTPS_FAILED", "certificate", cert.id, "CRITICAL", f"{cert.primary_domain} HTTPS 检查失败", detail)
        _finish(task, failed == 0, summary=f"检测 {passed + failed} 个域名：{passed} 通过 · {failed} 警告或失败",
                error=None if failed == 0 else f"{failed} 个域名 HTTPS 检查未通过", error_code=None if failed == 0 else "HTTPS_CHECK_FAILED")
    except Exception as exc:  # noqa: BLE001
        logger.exception("https_check failed")
        _finish(task, False, error=str(exc)[:300], error_code="SYS.INTERNAL")


@shared_task(name="cscm.tasks.jobs.cert_renew")
def _cert_renew(task_id: int):
    """手动 / 自动续期（docs/workflows.html）：certbot renew --cert-name <lineage>。

    未进入续期窗口时 Certbot 不签发 → SKIPPED；--force-renewal 需显式确认（前端确认后
    记录在任务 params）。续期成功后按证书的 autoDeploy 自动创建部署任务（Deploy Hook 的
    平台侧实现，等效 hook 触发）。
    """
    task = _load(task_id)
    if not task:
        return
    try:
        from apps.cscm.services.certbot import certbot_bin, config_dirs, lineage_dir
        from apps.cscm.services.x509 import parse_pem
        from apps.cscm.models import Certificate

        cert = Certificate.objects.filter(id=(task.params or {}).get("certificateId")).first()
        if not cert:
            _finish(task, False, error="证书不存在或已删除", error_code="SYS.NOT_FOUND")
            return
        force = bool((task.params or {}).get("force"))
        append_log(task.id, f"certbot renew --cert-name {cert.lineage_name}" + ("（强制续期）" if force else ""))
        cmd = [certbot_bin(), "renew", "--cert-name", cert.lineage_name, "--non-interactive",
               "--config-dir", config_dirs()[0], "--work-dir", config_dirs()[1], "--logs-dir", config_dirs()[2]]
        if force:
            cmd.append("--force-renewal")
        code, output = run(cmd, on_line=lambda line: append_log(task.id, "  " + line[:200]))
        if code != 0:
            raise ValueError(f"certbot renew 退出码 {code}：\n" + "\n".join(output.splitlines()[-6:]))
        if "No renewals were attempted" in output or "not due for renewal" in output:
            append_log(task.id, "未进入续期窗口（剩余有效期 > 1/3），Certbot 未签发", level="WARN")
            _finish(task, True, final_status="SKIPPED",
                    summary="未进入续期窗口；如需立即续期请使用强制续期（受速率限制约束）")
            return
        # 解析新证书并回写（与 Deploy Hook 命令共用同一用例）
        from apps.cscm.services.cert_ops import refresh_after_renew

        meta = refresh_after_renew(cert, deploy=False)     # 部署任务由下方按 auto_deploy 创建
        append_log(task.id, f"续期成功：新到期 {meta['not_after']:%Y-%m-%d}", level="SUCCESS")
        # Deploy Hook：自动部署开关打开时创建部署任务（docs/workflows.html Deploy Hook）
        if cert.auto_deploy:
            from apps.cscm.tasks.framework import submit

            try:
                hook_task = submit("CERT_DEPLOY", f"续期后自动部署 {cert.certificate_name}",
                                   params={"certificateId": cert.id}, trigger="hook",
                                   user=None, certificate_id=cert.id, server_id=cert.server_id,
                                   dedupe_keys=(("certificate_id", cert.id),))
                append_log(task.id, f"已创建自动部署任务 {hook_task.task_no}")
            except Exception as hook_err:  # noqa: BLE001 部署任务创建失败不否定续期结果
                append_log(task.id, f"自动部署任务创建失败：{hook_err}", level="WARN")
        _finish(task, True, summary=f"续期成功，新到期 {meta['not_after']:%Y-%m-%d}")
    except Exception as exc:  # noqa: BLE001
        logger.exception("cert_renew failed")
        append_log(task.id, f"续期失败：{str(exc)[:400]}", level="ERROR")
        _finish(task, False, error=str(exc)[:800], error_code="RENEW_FAILED")


# certbot / run 导入复用（模块内已定义 run）
def run(cmd, on_line=None, timeout=840):
    from apps.cscm.services.certbot import run as _run

    return _run(cmd, on_line=on_line, timeout=timeout)


# ============================================================ 阶段 5：监控告警任务
from apps.cscm.services.alerts import raise_alert as _alert      # noqa: E402  告警去重 / 静默 / 通知统一在 services.alerts
from apps.cscm.services.alerts import resolve_alerts as _resolve_alerts  # noqa: E402


def _expiry_level(not_after, today) -> str:
    """到期级别（docs/workflows.html 阈值统一在 services.expiry）。"""
    from apps.cscm.services.expiry import expiry_level

    return expiry_level(not_after, today)


@shared_task(name="cscm.tasks.monitoring.scan_expiry")
def _scan_expiry():
    """每日 02:00 到期扫描：重算 expiry_level、产生 / 关闭告警（docs/modules.html）。"""
    from apps.cscm.models import Certificate

    today = timezone.localdate()
    changed = {"scanned": 0, "alerts": 0, "resolved": 0}
    for cert in Certificate.objects.exclude(status="ARCHIVED"):
        changed["scanned"] += 1
        level = _expiry_level(cert.not_after, today)
        if cert.not_after and cert.not_after.date() < today and cert.status in ("ACTIVE", "ERROR"):
            level = "EXPIRED"
        if cert.expiry_level != level:
            cert.expiry_level = level
            cert.save(update_fields=["expiry_level", "update_time"])
        if cert.status == "ARCHIVED":
            continue
        days = (cert.not_after.date() - today).days if cert.not_after else None
        if level in ("REMIND", "WARN", "CRITICAL"):
            label = {"REMIND": "提醒", "WARN": "警告", "CRITICAL": "严重警告"}[level]
            sev = "WARN" if level in ("REMIND", "WARN") else "CRITICAL"
            _alert("CERT_EXPIRING", "certificate", cert.id, sev,
                   f"{cert.primary_domain} 将在 {days} 天后到期",
                   f"证书到期级别：{label}（剩 {days} 天，{cert.not_after:%Y-%m-%d}）")
            changed["alerts"] += 1
        elif level == "EXPIRED":
            _alert("CERT_EXPIRED", "certificate", cert.id, "CRITICAL",
                   f"{cert.primary_domain} 证书已过期",
                   f"已于 {cert.not_after:%Y-%m-%d} 过期，请立即处理")
            changed["alerts"] += 1
        else:
            _resolve_alerts("CERT_EXPIRING", "certificate", cert.id)
            _resolve_alerts("CERT_EXPIRED", "certificate", cert.id)
            changed["resolved"] += 1
    logger.info("scan_expiry: %s", changed)
    return changed


@shared_task(name="cscm.tasks.monitoring.check_https")
def _check_https():
    """每 10 分钟 HTTPS 健康检查：TLS 握手 + 指纹比对 → ssl_health_check（docs/modules.html）。"""
    from apps.cscm.models import Certificate, HealthCheck, Server
    from apps.cscm.services.deploy import health_check

    changed = {"checked": 0, "failed": 0}
    for cert in Certificate.objects.filter(status="ACTIVE").exclude(deployed_version=""):
        server = Server.objects.filter(id=cert.server_id, ssh_status="ONLINE").first()
        if not server:
            continue
        changed["checked"] += 1
        ok, detail = health_check(server.host, cert.primary_domain, cert.fingerprint_sha256,
                                  connectivity_only=(cert.health_check_mode == "connectivity_only"),
                                  port=server.https_port or 443)
        result = "PASS" if ok else "FAIL"
        HealthCheck.objects.create(
            certificate_id=cert.id, server_id=server.id, domain_name=cert.primary_domain,
            check_type="https", result=result, error_message="" if ok else detail,
            check_time=timezone.now())
        if ok:
            _resolve_alerts("HTTPS_FAILED", "certificate", cert.id)
        else:
            changed["failed"] += 1
            _alert("HTTPS_FAILED", "certificate", cert.id, "CRITICAL",
                   f"{cert.primary_domain} HTTPS 检查失败", detail)
    logger.info("check_https: %s", changed)
    return changed


@shared_task(name="cscm.tasks.certbot.renew_all")
def _renew_all():
    """每日 03:17 / 15:17 certbot 续期检查：为开启自动续期的有效证书逐张创建 CERT_RENEW 任务（未进窗口的任务以 SKIPPED 结束）。"""
    from apps.cscm.models import Certificate
    from apps.cscm.tasks.framework import submit

    dispatched, skipped = [], 0
    active = set(SslTask.objects.filter(task_type="CERT_RENEW", task_status__in=("PENDING", "QUEUED", "RUNNING", "RETRYING"))
                 .values_list("certificate_id", flat=True))
    for cert in Certificate.objects.filter(status="ACTIVE", auto_renew=True).order_by("id"):
        if cert.id in active:
            skipped += 1
            continue
        try:
            t = submit("CERT_RENEW", f"自动续期 {cert.primary_domain}", params={"certificateId": cert.id},
                       trigger="scheduled", user=None, certificate_id=cert.id, server_id=cert.server_id,
                       dedupe_keys=(("certificate_id", cert.id),))
            dispatched.append(t.task_no)
        except Exception as exc:  # noqa: BLE001 单张去重冲突不影响其他
            skipped += 1
            logger.debug("renew_all skip %s: %s", cert.primary_domain, exc)
    logger.info("renew_all: dispatched=%s skipped=%s", len(dispatched), skipped)
    return {"dispatched": dispatched, "skipped": skipped}


@shared_task(name="cscm.tasks.servers.check_all")
def _check_all_servers():
    """每 5 分钟全量服务器检测：逐台派发 SERVER_CHECK 任务（docs：批量检测）。"""
    from apps.cscm.models import Server
    from apps.cscm.tasks.framework import submit

    dispatched = []
    for server in Server.objects.exclude(status="DISABLED"):
        try:
            t = submit("SERVER_CHECK", f"服务器检测 {server.server_name}", params={"server_id": server.id},
                       trigger="scheduled", server_id=server.id,
                       dedupe_keys=(("server_id", server.id),))
            dispatched.append(t.task_no)
        except Exception as exc:  # noqa: BLE001 单台去重冲突不影响其他
            logger.debug("check_all skip %s: %s", server.server_name, exc)
    return {"dispatched": dispatched}


@shared_task(name="cscm.tasks.certificates.verify_all")
def _verify_all():
    """每日 02:15 证书有效性检测：解析 lineage，比对指纹与有效期（docs/modules.html）。"""
    from apps.cscm.services.certbot import lineage_dir
    from apps.cscm.services.x509 import parse_pem
    from apps.cscm.models import Certificate

    changed = {"verified": 0, "mismatch": 0, "recovered": 0}
    from django.db.models import Q

    # 同时覆盖 ACTIVE 与此前被置为 ERROR 的证书：后者复检通过后自愈，避免永远不再被检测
    for cert in Certificate.objects.filter(Q(status="ACTIVE") | Q(status="ERROR")):
        path = lineage_dir(cert.lineage_name) / "cert.pem"
        if not path.exists():
            continue
        meta = parse_pem(path.read_text())
        changed["verified"] += 1
        cert.last_verify_time = timezone.now()
        if meta["fingerprint"] != cert.fingerprint_sha256:
            changed["mismatch"] += 1
            cert.status = "ERROR"
            cert.error_message = "证书文件指纹与中央库不一致（可能被人为替换）"
            _alert("CERT_MISMATCH", "certificate", cert.id, "CRITICAL",
                   f"{cert.primary_domain} 证书文件与库内指纹不一致", str(cert.error_message))
        elif cert.status == "ERROR" and cert.deployed_version and meta["not_after"] > timezone.now():
            changed["recovered"] += 1
            cert.status = "ACTIVE"
            cert.error_message = ""
            _resolve_alerts("CERT_MISMATCH", "certificate", cert.id)
        cert.save(update_fields=["last_verify_time", "status", "error_message", "update_time"])
    logger.info("verify_all: %s", changed)
    return changed


@shared_task(name="cscm.tasks.monitoring.check_dns")
def _check_dns():
    """每日 02:30 DNS 解析检测：中央服务器解析 A / CNAME 记录并与所属服务器比对。"""
    from apps.cscm.models import Domain

    changed = {"ok": 0, "fail": 0, "cred_expiring": 0, "cred_expired": 0}
    # 凭证有效期由人工录入（docs/modules.html）：到期前 7 天提醒，过期置 EXPIRED 并停止用于申请 / 续期
    from apps.cscm.models import DnsProvider

    from django.utils import timezone as _tz

    now = _tz.now()
    for p in DnsProvider.objects.exclude(status="DISABLED"):
        exp = p.credential_expires_at
        if not exp:
            continue
        if exp <= now:
            if p.credential_status != "EXPIRED":
                p.credential_status = "EXPIRED"
                p.save(update_fields=["credential_status", "update_time"])
            changed["cred_expired"] += 1
            _alert("DNS_CREDENTIAL_EXPIRED", "dns_provider", p.id, "CRITICAL", f"{p.provider_name} 凭证已过期",
                   f"Zone {p.zone_name} 的 API 凭证已于 {lt(exp):%Y-%m-%d} 过期，申请与续期将失败，请立即轮换凭证")
        elif exp <= now + _tz.timedelta(days=7):
            changed["cred_expiring"] += 1
            _alert("DNS_CREDENTIAL_EXPIRING", "dns_provider", p.id, "WARN", f"{p.provider_name} 凭证将在 7 天内过期",
                   f"Zone {p.zone_name} 的 API 凭证将于 {lt(exp):%Y-%m-%d} 过期，请及时轮换")
        else:
            _resolve_alerts("DNS_CREDENTIAL_EXPIRED", "dns_provider", p.id)
            _resolve_alerts("DNS_CREDENTIAL_EXPIRING", "dns_provider", p.id)
    for d in Domain.objects.exclude(status="DISABLED"):
        try:
            status, rtype, ips, note = _dns_probe(d)
            d.dns_check_status, d.record_type = status, rtype
            d.record_value = ips[0] if ips else ""
            changed["ok" if status == "OK" else "fail"] += 1
            if status == "OK":
                _resolve_alerts("DNS_CHECK", "domain", d.id)
            else:
                _alert("DNS_CHECK", "domain", d.id, "WARN", f"{d.domain_name} 解析异常", note or status)
        except Exception as exc:  # noqa: BLE001
            d.dns_check_status = "FAIL"
            changed["fail"] += 1
            _alert("DNS_CHECK", "domain", d.id, "WARN", f"{d.domain_name} 解析失败", str(exc)[:200])
        d.last_dns_check_time = timezone.now()
        d.save(update_fields=["dns_check_status", "record_type", "record_value", "last_dns_check_time", "update_time"])
    logger.info("check_dns: %s", changed)
    return changed


@shared_task(name="cscm.tasks.deployments.compensate")
def _compensate():
    """每 30 分钟补偿部署：中央已续期（指纹变化）但服务器未更新且在线 → 创建部署任务。"""
    from apps.cscm.models import Certificate, Server
    from apps.cscm.tasks.framework import submit

    from apps.cscm.services.deploy import _combined_checksum

    def _is_current(cert) -> bool:
        """服务器已是最新：中央 lineage 的组合校验值（fullchain+privkey）与上次部署一致。
        注意不能用指纹比较——deployed_checksum 是组合校验值，与证书指纹永远不相等。"""
        if not cert.deployed_checksum:
            return False
        try:
            return _combined_checksum(cert.lineage_name) == cert.deployed_checksum
        except Exception:  # noqa: BLE001 lineage 不可读（如导入证书）→ 视为待部署
            return False

    created = []
    for cert in Certificate.objects.filter(status="ACTIVE", auto_deploy=True).exclude(deployed_version=""):
        if _is_current(cert):
            continue                                    # 服务器已是最新
        server = Server.objects.filter(id=cert.server_id, ssh_status="ONLINE").first()
        if not server:
            continue                                    # 离线服务器等恢复后由本任务补偿
        try:
            t = submit("CERT_DEPLOY", f"补偿部署 {cert.certificate_name}",
                       params={"certificateId": cert.id}, trigger="compensate",
                       server_id=server.id, certificate_id=cert.id,
                       dedupe_keys=(("certificate_id", cert.id),))
            created.append(t.task_no)
        except Exception:  # noqa: BLE001 已有进行中的部署任务 → 跳过
            pass
    return {"compensated": created}


@shared_task(name="cscm.tasks.reconcile")
def _reconcile():
    """每 5 分钟补偿重投：QUEUED 超 3 分钟仍无 Worker 消费的任务重投（共享 Redis allkeys-lru 兜底）。"""
    from datetime import timedelta

    from apps.cscm.models import SslTask

    threshold = timezone.now() - timedelta(minutes=3)
    stuck = SslTask.objects.filter(task_status="QUEUED", create_time__lt=threshold)
    requeued = []
    for t in stuck[:20]:
        result = current_app.send_task(f"cscm.tasks.jobs.{t.task_type.lower()}",
                                       args=[t.id], queue=t.queue)
        t.celery_task_id = result.id
        t.save(update_fields=["celery_task_id", "update_time"])
        requeued.append(t.task_no)
    if requeued:
        logger.warning("reconcile requeued: %s", requeued)
    return {"requeued": requeued}


@shared_task(name="cscm.tasks.system.clean_retention")
def _clean_retention():
    """每周保留期清理（docs/database-ops.html 数据保留策略；唯一物理删除场景）。"""
    from datetime import timedelta

    from apps.cscm.models import Alert, HealthCheck, SslTask, TaskLog

    from apps.cscm.models import NotificationLog
    from apps.system.models import Config

    def cfg(key, default):
        v = Config.objects.filter(key=key).values_list("value", flat=True).first()
        try:
            return int(v) if v not in (None, "") else default
        except (TypeError, ValueError):
            return default

    def cut(days):
        return timezone.now() - timedelta(days=days)

    # 保留期（docs/database-ops.html 数据保留策略）：任务日志 90 天 / 健康检查 30 天 / 已恢复告警 180 天 / 通知记录 90 天 / 成功任务 180 天
    c1 = TaskLog.objects.filter(create_time__lt=cut(cfg("retention.task_log_days", 90))).delete()[0]
    c2 = HealthCheck.objects.filter(create_time__lt=cut(cfg("retention.health_check_days", 30))).delete()[0]
    c3 = Alert.objects.filter(status="RESOLVED", create_time__lt=cut(cfg("retention.alert_days", 180))).delete()[0]
    c4 = SslTask.objects.filter(task_status__in=("SUCCESS", "SKIPPED"),
                                create_time__lt=cut(cfg("retention.finished_task_days", 180))).delete()[0]
    c5 = NotificationLog.objects.filter(sent_at__lt=cut(cfg("retention.notification_log_days", 90))).delete()[0]
    return {"task_logs": c1, "health_checks": c2, "resolved_alerts": c3, "finished_tasks": c4, "notification_logs": c5}


@shared_task(name="cscm.tasks.jobs.notification")
def _notification(task_id: int):
    task = _load(task_id)
    if not task:
        return
    from apps.cscm.services.notify import notify_channels

    params = task.params or {}
    results = notify_channels(level=params.get("level", "INFO"),
                              subject=params.get("subject", "CSCM 通知"),
                              body=params.get("body", ""),
                              alert_id=params.get("alertId"))
    sent = [r for r in results if r["status"] == "SUCCESS"]
    failed = [r for r in results if r["status"] == "FAILED"]
    summary = f"已推送 {len(sent)} 个渠道" + (f"，失败 {len(failed)} 个：" + "、".join(f["channel"] for f in failed) if failed else "")
    _finish(task, not failed, summary=summary,
            error="；".join(f"{f['channel']}: {f['detail']}" for f in failed) or "",
            error_code="NOTIFY.CHANNEL_FAILED" if failed else "")
