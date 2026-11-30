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
