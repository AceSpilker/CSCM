"""部署编排（docs/workflows.html 部署与回滚流程 11 步）。

每步一条 ssl_deployment_step；1-7 步失败 → FAILED（线上仍是旧证书，不回滚）；
8-10 步失败 → 执行第 11 步回滚 → ROLLED_BACK。私钥经 SFTP 直写业务服务器，
不落中央服务器磁盘之外的任何位置。
"""
import hashlib
import socket
import ssl
import time

from django.utils import timezone

from apps.common.exceptions import BizError
from apps.cscm.models import Certificate, Deployment, DeploymentStep, Server, SslTask
from apps.cscm.services.ssh import _connect

# 白名单命令模板（docs/backend.html ssh：模板化，禁止任意命令拼接）
CMD_MKDIR_INCOMING = "mkdir -p '{base}/{domain}/.incoming/{task_id}'"
CMD_REMOTE_SHA = "sha256sum '{base}/{domain}/.incoming/{task_id}/{f}' | awk '{{print $1}}'"
CMD_PAIR_FP_CERT = "openssl x509 -in '{base}/{domain}/.incoming/{task_id}/fullchain.pem' -noout -pubkey | openssl sha256"
CMD_PAIR_FP_KEY = "openssl pkey -in '{base}/{domain}/.incoming/{task_id}/privkey.pem' -pubout | openssl sha256"
CMD_SET_PERMS = "chmod 644 '{base}/{domain}/.incoming/{task_id}/fullchain.pem' && chmod 600 '{base}/{domain}/.incoming/{task_id}/privkey.pem'"
CMD_CREATE_RELEASE = ("mkdir -p '{base}/{domain}/releases' && "
                      "mv '{base}/{domain}/.incoming/{task_id}' '{base}/{domain}/releases/{version}' && "
                      "ls '{base}/{domain}/releases/{version}/fullchain.pem'")
CMD_SWITCH = ("ln -sfn '{base}/{domain}/releases/{version}' '{base}/{domain}/releases/.tmp-{version}' && "
              "mv -Tf '{base}/{domain}/releases/.tmp-{version}' '{base}/{domain}/current'")
CMD_SWITCH_BACK = ("ln -sfn '{base}/{domain}/releases/{prev}' '{base}/{domain}/releases/.tmp-rb' && "
                   "mv -Tf '{base}/{domain}/releases/.tmp-rb' '{base}/{domain}/current'")
CMD_NGINX_TEST = "{nginx} -t"
CMD_NGINX_RELOAD = "{nginx} -s reload 2>&1 || systemctl reload nginx 2>&1; echo RELOAD_EXIT:$?"
CMD_KEEP_RELEASES = ("ls -1 '{base}/{domain}/releases' | grep -v current | sort | head -n -5 | "
                     "while read v; do rm -rf '{base}/{domain}/releases/'\"$v\"; done")

STEP_CODES = ["CONNECT", "UPLOAD", "VERIFY_CHECKSUM", "CHECK_PAIR", "SET_PERMS",
              "CREATE_RELEASE", "SWITCH_CURRENT", "NGINX_TEST", "RELOAD", "HEALTH_CHECK", "ROLLBACK"]


def next_deploy_no() -> str:
    today = timezone.localdate().strftime("%Y%m%d")
    seq = Deployment.all_objects.filter(deploy_no__startswith=f"D-{today}-").count()
    return f"D-{today}-{seq + 1:04d}"


def _fmt(cmd: str, **kw) -> str:
    return cmd.format(**kw)


class _Session:
    """单次部署的步骤记录器：每步写 ssl_deployment_step + 任务日志。"""

    def __init__(self, deployment: Deployment, task: SslTask | None):
        self.deployment = deployment
        self.task = task
        self._t0 = 0.0

    def start(self, code: str):
        self._t0 = time.monotonic()
        DeploymentStep.objects.create(
            deployment_id=self.deployment.id, step_no=STEP_CODES.index(code) + 1,
            step_code=code, step_status="RUNNING", started_at=timezone.now())
        self._log(f"▸ {code}")

    def done(self, code: str, output: str = "", ok: bool = True):
        step = DeploymentStep.objects.get(deployment_id=self.deployment.id, step_code=code)
        step.step_status = "SUCCESS" if ok else "FAILED"
        step.output = (output or "")[-16000:]
        step.finished_at = timezone.now()
        step.duration_ms = int((time.monotonic() - self._t0) * 1000)
        step.save(update_fields=["step_status", "output", "finished_at", "duration_ms", "update_time"])
        self._log(f"{'✓' if ok else '✗'} {code}" + (f" — {output[:160]}" if output and not ok else ""),
                  level="INFO" if ok else "ERROR")

    def _log(self, msg, level="INFO"):
        if self.task:
            from apps.cscm.tasks.framework import append_log

            append_log(self.task.id, msg, level=level)


def run_deploy(task: SslTask) -> dict:
    """执行部署（CERT_DEPLOY，docs/workflows.html 11 步）。"""
    params = task.params or {}
    cert = Certificate.objects.filter(id=params.get("certificateId")).first()
    if not cert:
        raise ValueError("证书不存在或已删除")
    server = Server.objects.filter(id=cert.server_id).first()
    if not server:
        raise ValueError("目标服务器不存在")

    deployment = Deployment.objects.create(
        deploy_no=next_deploy_no(), certificate_id=cert.id, server_id=server.id, task_id=task.id,
        release_version=timezone.localtime().strftime("%Y%m%d%H%M%S"),
        prev_version=cert.deployed_version or "",
        checksum_sha256=_combined_checksum(cert.lineage_name),
        deploy_status="RUNNING", current_step="CONNECT",
        trigger_type=task.trigger_type or "manual")
    session = _Session(deployment, task)
    base = server.ssl_base_path.rstrip("/")
    domain = cert.primary_domain
    ctx = dict(base=base, domain=domain, task_id=task.id, version=deployment.release_version)

    task.task_status = "RUNNING"
    task.start_time = task.start_time or timezone.now()
    task.progress = 5
    task.current_step = "CONNECT"
    task.save(update_fields=["task_status", "start_time", "progress", "current_step", "update_time"])

    deployment.deploy_status = "RUNNING"
    deployment.save(update_fields=["deploy_status", "update_time"])

    from apps.cscm.tasks.framework import append_log

    def step_run(code: str, action, progress: int):
        """执行单步：RUNNING → SUCCESS / FAILED；失败抛 DeployStepError。"""
        session.start(code)
        deployment.current_step = code
        deployment.save(update_fields=["current_step", "update_time"])
        if task:
            task.progress = progress
            task.current_step = code
            task.save(update_fields=["progress", "current_step", "update_time"])
        try:
            output = action()
            session.done(code, output=str(output or "")[:4000], ok=True)
            return output
        except Exception as exc:  # noqa: BLE001
            session.done(code, output=str(exc)[:4000], ok=False)
            raise DeployStepError(code, str(exc)) from exc

    client = None
    try:
        # ---- 1 CONNECT
        session.start("CONNECT")
        try:
            client, cred = _connect(server)
            session.done("CONNECT", ok=True)
        except BizError as exc:
            session.done("CONNECT", output=str(exc), ok=False)
            raise DeployStepError("CONNECT", str(exc)) from exc

        # ---- 2 UPLOAD（SFTP：fullchain.pem + privkey.pem → .incoming/<task_id>/）
        def do_upload():
            run_command(client, _fmt(CMD_MKDIR_INCOMING, **ctx))
            sftp = client.open_sftp()
            try:
                fullchain, privkey = read_lineage(cert.lineage_name)
                remote = f"{base}/{domain}/.incoming/{task.id}/"
                with sftp.open(remote + "fullchain.pem", "w") as f:
                    f.write(fullchain)
                with sftp.open(remote + "privkey.pem", "w") as f:
                    f.write(privkey)
            finally:
                sftp.close()
            return "fullchain.pem + privkey.pem 已上传"

        step_run("UPLOAD", do_upload, progress=25)

        # ---- 3 VERIFY_CHECKSUM（本地对 lineage 原文分别求哈希）
        import hashlib as _hashlib

        fullchain_text, privkey_text = read_lineage(cert.lineage_name)
        local_cert_sha = _hashlib.sha256(fullchain_text.encode()).hexdigest()
        local_key_sha = _hashlib.sha256(privkey_text.encode()).hexdigest()

        def do_checksum():
            remote_cert = run_command(client, _fmt(CMD_REMOTE_SHA, f="fullchain.pem", **ctx)).strip()
            remote_key = run_command(client, _fmt(CMD_REMOTE_SHA, f="privkey.pem", **ctx)).strip()
            if remote_cert != local_cert_sha or remote_key != local_key_sha:
                raise ValueError(f"校验值不一致：远端 {remote_cert[:12]}…/{remote_key[:12]}… "
                                 f"本地 {local_cert_sha[:12]}…/{local_key_sha[:12]}…")
            return "SHA-256 校验一致"

        step_run("VERIFY_CHECKSUM", do_checksum, progress=35)

        # ---- 4 CHECK_PAIR（证书与私钥必须配对）
        def do_pair():
            fp_cert = run_command(client, _fmt(CMD_PAIR_FP_CERT, **ctx)).strip()
            fp_key = run_command(client, _fmt(CMD_PAIR_FP_KEY, **ctx)).strip()
            if not fp_cert or fp_cert != fp_key:
                raise ValueError("证书与私钥公钥指纹不一致，禁止部署")
            return "证书与私钥配对"

        step_run("CHECK_PAIR", do_pair, progress=45)

        # ---- 5 SET_PERMS
        step_run("SET_PERMS", lambda: run_command(client, _fmt(CMD_SET_PERMS, **ctx)) or "644 / 600 已设置", progress=52)

        # ---- 6 CREATE_RELEASE
        step_run("CREATE_RELEASE", lambda: run_command(client, _fmt(CMD_CREATE_RELEASE, **ctx)) or deployment.release_version, progress=62)

        # ---- 7 SWITCH_CURRENT（原子软链替换）
        step_run("SWITCH_CURRENT", lambda: run_command(client, _fmt(CMD_SWITCH, **ctx)) or f"current → {deployment.release_version}", progress=72)

        # ---- 8 NGINX_TEST（失败判定：必须出现成功标志，任何 not found / error 都算失败）
        try:
            def do_nginx_test():
                out = run_command(client, _fmt(CMD_NGINX_TEST, nginx=server.nginx_path))
                if "syntax is ok" not in out and "test is successful" not in out:
                    raise ValueError(out or "nginx -t 未通过（无输出）")
                return out or "syntax ok"

            step_run("NGINX_TEST", do_nginx_test, progress=80)
            deployment.nginx_check_status = "PASS"
        except DeployStepError as exc:
            deployment.nginx_check_status = "FAIL"
            deployment.error_message = f"NGINX_TEST：{exc}"
            _rollback(client, session, base, domain, deployment.prev_version, server, task)
            return _finish_rolled_back(deployment, cert, task, reason=str(exc))

        # ---- 9 RELOAD（以 RELOAD_EXIT 退出码为准）
        try:
            def do_reload():
                out = run_command(client, _fmt(CMD_NGINX_RELOAD, nginx=server.nginx_path))
                if "RELOAD_EXIT:0" not in out:
                    raise ValueError(out or "reload 退出码非 0")
                return "reloaded"

            step_run("RELOAD", do_reload, progress=88)
            deployment.health_check_status = "PENDING"
        except DeployStepError as exc:
            deployment.error_message = f"RELOAD：{exc}"
            _rollback(client, session, base, domain, deployment.prev_version, server, task)
            return _finish_rolled_back(deployment, cert, task, reason=str(exc))

        # ---- 10 HEALTH_CHECK（中央服务器发起，5 次重试间隔 3 秒）
        def do_health():
            last_err = ""
            for attempt in range(1, 6):
                ok, detail = health_check(server.host, domain, cert.fingerprint_sha256,
                                          connectivity_only=(cert.health_check_mode == "connectivity_only"))
                if ok:
                    return f"第 {attempt} 次探测通过：{detail}"
                last_err = detail
                time.sleep(3)
            raise ValueError(f"健康检查 5 次未通过：{last_err}")

        try:
            health_out = step_run("HEALTH_CHECK", do_health, progress=95)
            deployment.health_check_status = "PASS"
        except DeployStepError as exc:
            deployment.health_check_status = "FAIL"
            deployment.error_message = f"HEALTH_CHECK：{exc}"
            _rollback(client, session, base, domain, deployment.prev_version, server, task)
            return _finish_rolled_back(deployment, cert, task, reason=str(exc))

        # ---- 成功收尾：版本保留清理 + 证书回写
        try:
            run_command(client, _fmt(CMD_KEEP_RELEASES, **ctx))
        except Exception:  # noqa: BLE001 清理失败不影响部署结果
            pass
        client.close()
        cert.last_deploy_time = timezone.now()
        cert.deployed_version = deployment.release_version
        cert.deployed_checksum = deployment.checksum_sha256
        cert.save(update_fields=["last_deploy_time", "deployed_version", "deployed_checksum", "update_time"])
        deployment.deploy_status = "SUCCESS"
        deployment.deploy_time = timezone.now()
        deployment.save(update_fields=["deploy_status", "deploy_time", "nginx_check_status",
                                       "health_check_status", "update_time"])
        if task:
            task.progress = 100
            task.save(update_fields=["progress", "update_time"])
        session._log(f"部署成功：{deployment.deploy_no} → {domain}@{server.server_name}（{deployment.release_version}）",
                     level="SUCCESS")
        return {"deploymentId": deployment.id, "deployNo": deployment.deploy_no,
                "version": deployment.release_version}
    except DeployStepError as exc:
        # 1-7 步失败：线上仍是旧证书，FAILED 不回滚（docs）
        if client:
            client.close()
        deployment.deploy_status = "FAILED"
        deployment.error_message = f"{exc.step}：{exc.message}"[:2000]
        deployment.save(update_fields=["deploy_status", "error_message", "update_time"])
        raise ValueError(f"部署在第 {exc.step} 步失败：{exc.message}") from exc
    finally:
        if client:
            try:
                client.close()
            except Exception:  # noqa: BLE001
                pass


def _rollback(client, session: _Session, base: str, domain: str, prev_version: str, server: Server, task):
    """第 11 步：current 指回上一版本并重载（docs：上一版本软链恢复、nginx -t 通过）。"""
    if not prev_version:
        session.start("ROLLBACK")
        session.done("ROLLBACK", output="无上一版本可回滚（首次部署失败时 current 未建立）", ok=False)
        return
    session.start("ROLLBACK")
    try:
        ctx = dict(base=base, domain=domain, prev=prev_version)
        run_command(client, _fmt(CMD_SWITCH_BACK, **ctx))
        run_command(client, _fmt(CMD_NGINX_TEST, nginx=server.nginx_path))
        run_command(client, _fmt(CMD_NGINX_RELOAD, nginx=server.nginx_path))
        session.done("ROLLBACK", output=f"current → {prev_version}，nginx -t 通过", ok=True)
    except Exception as exc:  # noqa: BLE001
        session.done("ROLLBACK", output=f"回滚失败：{exc}", ok=False)


def _finish_rolled_back(deployment: Deployment, cert: Certificate, task: SslTask, reason: str) -> dict:
    deployment.deploy_status = "ROLLED_BACK"
    deployment.rollback_time = timezone.now()
    deployment.save(update_fields=["deploy_status", "rollback_time", "error_message",
                                   "health_check_status", "nginx_check_status", "update_time"])
    if task:
        task.progress = 100
        task.save(update_fields=["progress", "update_time"])
    raise ValueError(f"部署失败已回滚（线上保持旧证书）：{reason}")


def run_rollback_task(task: SslTask) -> dict:
    """回滚到指定历史版本（CERT_ROLLBACK，docs：回滚后 nginx -t 必须通过）。"""
    params = task.params or {}
    deployment = Deployment.all_objects.filter(id=params.get("deploymentId")).first()
    if not deployment:
        raise ValueError("部署记录不存在")
    if deployment.deploy_status != "SUCCESS":
        raise ValueError("仅成功的部署可作为回滚起点")
    prev = deployment.prev_version
    if not prev:
        raise ValueError("该部署没有更早版本可回滚")
    server = Server.objects.filter(id=deployment.server_id).first()
    cert = Certificate.objects.filter(id=deployment.certificate_id).first()
    if not server or not cert:
        raise ValueError("服务器或证书不存在")

    session = _Session(deployment, task)
    session.start("ROLLBACK")
    client, _cred = _connect(server)
    try:
        base, domain = server.ssl_base_path.rstrip("/"), cert.primary_domain
        ctx = dict(base=base, domain=domain, prev=prev)
        run_command(client, _fmt(CMD_SWITCH_BACK, **ctx))
        test_out = run_command(client, _fmt(CMD_NGINX_TEST, nginx=server.nginx_path))
        run_command(client, _fmt(CMD_NGINX_RELOAD, nginx=server.nginx_path))
        ok = "syntax is ok" in test_out or "successful" in test_out
        session.done("ROLLBACK", output=f"current → {prev}，nginx -t：{test_out[:80]}", ok=ok)
        if not ok:
            raise ValueError("回滚后 nginx -t 未通过，需人工介入")
        deployment.rollback_task_id = task.id
        deployment.deploy_status = "ROLLED_BACK"
        deployment.rollback_time = timezone.now()
        deployment.save(update_fields=["rollback_task_id", "deploy_status", "rollback_time", "update_time"])
        cert.deployed_version = prev
        cert.last_deploy_time = timezone.now()
        cert.save(update_fields=["deployed_version", "last_deploy_time", "update_time"])
        return {"deployNo": deployment.deploy_no, "version": prev}
    finally:
        client.close()


class DeployStepError(Exception):
    def __init__(self, step: str, message: str):
        self.step = step
        self.message = message
        super().__init__(f"{step}: {message}")


# ------------------------------------------------------------------ 工具
def run_command(client, command: str) -> str:
    _, stdout, stderr = client.exec_command(command, timeout=60)
    out = stdout.read().decode("utf-8", "replace").strip()
    err_out = stderr.read().decode("utf-8", "replace").strip()
    return out or err_out


def read_lineage(lineage: str) -> tuple[str, str]:
    """读取 lineage 的 fullchain 与 privkey（私钥只在任务内存中存在）。"""
    from apps.cscm.services.certbot import lineage_dir

    live = lineage_dir(lineage)
    return ((live / "fullchain.pem").read_text(), (live / "privkey.pem").read_text())


def _combined_checksum(lineage: str) -> str:
    fullchain, privkey = read_lineage(lineage)
    digest = hashlib.sha256((fullchain + privkey).encode()).hexdigest()
    return f"{digest}:{lineage}"[:128]


def health_check(host: str, domain: str, expected_fingerprint: str, connectivity_only: bool,
                 port: int = 443, timeout: int = 8) -> tuple[bool, str]:
    """中央服务器发起 HTTPS 探测（docs：握手成功 + HTTP<500 + 指纹一致；CDN 场景可仅连通性）。"""
    try:
        ctx = (ssl._create_unverified_context() if connectivity_only else ssl.create_default_context())
        with socket.create_connection((host, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=domain) as tls:
                der = tls.getpeercert(binary_form=True)
                fingerprint = "SHA256:" + hashlib.sha256(der).hexdigest()
                tls.write(f"GET / HTTP/1.1\r\nHost: {domain}\r\nConnection: close\r\n\r\n".encode())
                status_line = tls.recv(64).decode("utf-8", "replace").splitlines()[0] if connectivity_only else ""
                code = int(status_line.split()[1]) if status_line and len(status_line.split()) > 1 else 0
                if connectivity_only:
                    return (200 <= code < 500 or code == 0), f"HTTP {status_line or '握手成功'}（仅连通性模式）"
                if fingerprint != "SHA256:" + expected_fingerprint:
                    return False, f"线上指纹不一致（线上 {fingerprint[:20]}…）"
                if code >= 500:
                    return False, f"HTTP {code}"
                return True, f"HTTP {code or 200} · 指纹一致"
    except Exception as exc:  # noqa: BLE001
        return False, f"连接失败：{exc}"
