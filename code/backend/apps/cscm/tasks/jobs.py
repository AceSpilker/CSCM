"""Celery 任务实现（docs/backend.html 任务清单）。阶段 1：SERVER_CHECK / NGINX_CHECK。

每个任务：置 RUNNING → 执行 → SUCCESS / FAILED 回写；可重试错误按退避重试，
不可重试错误直接失败（重试上限见 TASK_TYPES，docs：失败任务不无限重试）。
"""
import logging

from celery import current_app, shared_task
from django.utils import timezone

from apps.cscm.models import Server, SslTask
from apps.cscm.services.ssh import check_server
from apps.cscm.tasks.framework import append_log

logger = logging.getLogger("apps.cscm.task")

FINAL = ("SUCCESS", "FAILED", "SKIPPED", "CANCELLED")


def _load(task_id: int) -> SslTask:
    task = SslTask.objects.filter(id=task_id).first()
    if not task or task.task_status in FINAL:
        return None
    task.task_status = "RUNNING"
    task.start_time = timezone.now()
    task.save(update_fields=["task_status", "start_time", "update_time"])
    return task


# 可重试任务 → 重投函数（失败任务不无限重试：上限见 TASK_TYPES，docs/api.html）
RETRYABLE_JOBS = {"SERVER_CHECK": "cscm.tasks.jobs.server_check", "NGINX_CHECK": "cscm.tasks.jobs.nginx_check",
                  "CERT_DEPLOY": "cscm.tasks.jobs.cert_deploy"}
# 不可重试错误：Host Key 指纹不符属安全问题，必须人工处理（docs/security.html 红线）
NON_RETRYABLE_CODES = {"SERVER.HOST_KEY_MISMATCH", "SERVER.SSH_AUTH_FAILED", "SERVER.NOT_FOUND"}


def _finish(task: SslTask, ok: bool, summary: str = "", error: str = "", error_code: str = ""):
    task.end_time = timezone.now()
    task.duration_ms = int((task.end_time - task.start_time).total_seconds() * 1000) if task.start_time else None
    task.task_status = "SUCCESS" if ok else "FAILED"
    task.result_summary = summary
    task.error_message = error
    task.error_code = error_code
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
    except ValueError as exc:
        append_log(task.id, f"部署失败：{str(exc)[:400]}", level="ERROR")
        _finish(task, False, error=str(exc)[:800],
                error_code="CERT.DEPLOY_FAILED", data=None)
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
        _finish(task, True,
                summary=f"签发成功，{result['notAfter']} 到期（Staging 环境不对互联网信任）",
                error_code="")
        append_log(task.id, f"申请完成：证书 id={result['certificateId']}", level="SUCCESS")
    except Exception as exc:  # noqa: BLE001 certbot 输出已进日志
        logger.exception("cert_issue failed")
        append_log(task.id, f"申请失败：{str(exc)[:400]}", level="ERROR")
        code = "CERT.DOMAIN_TAKEN" if "已被覆盖" in str(exc) or "DOMAIN_TAKEN" in str(exc) else "CERT.ISSUE_FAILED"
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
        # 解析新证书并回写
        meta = parse_pem((lineage_dir(cert.lineage_name) / "cert.pem").read_text())
        cert.not_before = meta["not_before"]
        cert.not_after = meta["not_after"]
        cert.serial_number = meta["serial"]
        cert.fingerprint_sha256 = meta["fingerprint"]
        cert.last_renew_time = timezone.now()
        cert.status = "ACTIVE"
        cert.save(update_fields=["not_before", "not_after", "serial_number", "fingerprint_sha256",
                                 "last_renew_time", "status", "update_time"])
        append_log(task.id, f"续期成功：新到期 {meta['not_after']:%Y-%m-%d}", level="SUCCESS")
        # Deploy Hook：自动部署开关打开时创建部署任务（docs/workflows.html Deploy Hook）
        if cert.auto_deploy:
            from apps.cscm.tasks.framework import submit

            try:
                hook_task = submit("CERT_DEPLOY", f"续期后自动部署 {cert.certificate_name}",
                                   params={"certificateId": cert.id}, trigger="hook",
                                   user=None, certificate_id=cert.id, server_id=cert.server_id,
                                   dedupe_keys=(("certificate_id", cert.id),))
                append_log(task.id, f"已创建自动部署任务 {hook_task.taskNo}")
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
def _alert(dedupe_type: str, object_type: str, object_id, level: str, title: str, content: str):
    """按「类型:对象类型:对象ID」去重的告警（docs/database-ops.html：重复出现累加次数）。"""
    from apps.cscm.models import Alert

    dedupe = f"{dedupe_type}:{object_type}:{object_id}"
    today = timezone.localdate().strftime("%Y%m%d")
    now = timezone.now()
    alert = Alert.all_objects.filter(dedupe_key=dedupe, status__in=("OPEN", "ACKNOWLEDGED")).first()
    if alert:
        alert.repeat_count += 1
        alert.last_seen_at = now
        alert.level = level
        alert.title, alert.content = title, content
        alert.save(update_fields=["repeat_count", "last_seen_at", "level", "title", "content", "update_time"])
        return alert
    seq = Alert.all_objects.filter(alert_no__startswith=f"A-{today}-").count() + 1
    alert = Alert.objects.create(
        alert_no=f"A-{today}-{seq:04d}", alert_type=dedupe_type, level=level,
        title=title, content=content, object_type=object_type, object_id=object_id or 0,
        dedupe_key=dedupe, status="OPEN", first_seen_at=now, last_seen_at=now)
    # 首次创建即按路由规则推送（docs：重复出现只累加次数，不重复轰炸）
    try:
        from apps.cscm.tasks.framework import submit

        submit("NOTIFICATION", f"告警通知 {alert.alert_no}",
               params={"alertId": alert.id, "level": level,
                       "subject": title, "body": content},
               trigger="system")
    except Exception:  # noqa: BLE001 通知投递失败不影响告警本身
        pass
    return alert


def _resolve_alerts(dedupe_type: str, object_type: str, object_id, keep_types=("CERT_EXPIRED",)):
    """恢复告警（docs：状态恢复后自动关闭并发送恢复通知）。"""
    from apps.cscm.models import Alert

    open_ones = Alert.all_objects.filter(
        dedupe_key__startswith=f"{dedupe_type}:{object_type}:{object_id}",
        status__in=("OPEN", "ACKNOWLEDGED"))
    for a in open_ones:
        if a.alert_type in keep_types and a.alert_type != dedupe_type:
            continue                      # 已过期的独立告警不因级别改善而误关
        a.status = "RESOLVED"
        a.resolved_at = timezone.now()
        a.save(update_fields=["status", "resolved_at", "update_time"])


def _expiry_level(not_after, today) -> str:
    if not_after is None:
        return ""
    days = (not_after.date() - today).days
    if days < 0:
        return "EXPIRED"
    if days <= 7:
        return "CRITICAL"
    if days <= 15:
        return "WARN"
    if days <= 30:
        return "REMIND"
    return "NORMAL"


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
                                  connectivity_only=(cert.health_check_mode == "connectivity_only"))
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

    changed = {"verified": 0, "mismatch": 0}
    for cert in Certificate.objects.filter(status="ACTIVE"):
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
        cert.save(update_fields=["last_verify_time", "status", "error_message", "update_time"])
    logger.info("verify_all: %s", changed)
    return changed


@shared_task(name="cscm.tasks.monitoring.check_dns")
def _check_dns():
    """每日 02:30 DNS 解析检测：中央服务器解析 A 记录并与登记值比对。"""
    import socket as _socket

    from apps.cscm.models import Domain

    changed = {"ok": 0, "fail": 0}
    for d in Domain.objects.exclude(status="DISABLED"):
        try:
            infos = _socket.getaddrinfo(d.domain_name, 443, _socket.AF_INET)
            ips = sorted({i[4][0] for i in infos})
            ok = not d.record_value or d.record_value in ips
            d.dns_check_status = "OK" if ok else "WARN"
            d.record_type, d.record_value = "A", ips[0]
            changed["ok" if ok else "fail"] += 1
            if ok:
                _resolve_alerts("DNS_CHECK", "domain", d.id)
            else:
                _alert("DNS_CHECK", "domain", d.id, "WARN",
                       f"{d.domain_name} 解析值与登记不一致", f"当前解析：{'、'.join(ips)}")
        except Exception as exc:  # noqa: BLE001
            d.dns_check_status = "FAIL"
            changed["fail"] += 1
            _alert("DNS_CHECK", "domain", d.id, "WARN",
                   f"{d.domain_name} 解析失败", str(exc)[:200])
        d.last_dns_check_time = timezone.now()
        d.save(update_fields=["dns_check_status", "record_type", "record_value",
                              "last_dns_check_time", "update_time"])
    logger.info("check_dns: %s", changed)
    return changed


@shared_task(name="cscm.tasks.deployments.compensate")
def _compensate():
    """每 30 分钟补偿部署：中央已续期（指纹变化）但服务器未更新且在线 → 创建部署任务。"""
    from apps.cscm.models import Certificate, Server
    from apps.cscm.tasks.framework import submit

    created = []
    for cert in Certificate.objects.filter(status="ACTIVE", auto_deploy=True).exclude(deployed_version=""):
        if cert.deployed_checksum and cert.fingerprint_sha256 in cert.deployed_checksum:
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

    def cut(days):
        return timezone.now() - timedelta(days=days)

    c1 = TaskLog.objects.filter(create_time__lt=cut(90)).delete()[0]
    c2 = HealthCheck.objects.filter(create_time__lt=cut(30)).delete()[0]
    c3 = Alert.objects.filter(status="RESOLVED", create_time__lt=cut(180)).delete()[0]
    c4 = SslTask.objects.filter(task_status__in=("SUCCESS", "SKIPPED"),
                                create_time__lt=cut(180)).delete()[0]
    return {"task_logs": c1, "health_checks": c2, "resolved_alerts": c3, "finished_tasks": c4}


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
