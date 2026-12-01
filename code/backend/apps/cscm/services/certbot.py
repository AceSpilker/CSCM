"""Certbot 命令构建与执行（docs/backend.html certbot 领域服务）。

独立 venv 的 certbot 二进制（CSCM_CERTBOT_BIN，docs/deployment.html）；开发一律 --staging
（docs：开发阶段的 ACME 一律 Staging，production 仅上线后并经授权）。子进程输出逐行回传，
经 Redactor 脱敏后写任务日志；凭证 INI 用完即删。
"""
import os
import shlex
import subprocess
from pathlib import Path

from django.conf import settings


def certbot_bin() -> str:
    raw = os.environ.get("CSCM_CERTBOT_BIN", "/opt/cscm/.venvs/certbot/bin/certbot")
    path = Path(raw)
    if not path.is_absolute():
        path = Path(settings.BASE_DIR) / path
    return str(path)


def config_dirs() -> tuple[str, str, str]:
    def _p(key: str, default: str) -> str:
        raw = os.environ.get(key, default)
        path = Path(raw)
        return str(path if path.is_absolute() else Path(settings.BASE_DIR) / path)

    return (_p("CSCM_CERTBOT_CONFIG_DIR", "./var/certbot/config"),
            _p("CSCM_CERTBOT_WORK_DIR", "./var/certbot/work"),
            _p("CSCM_CERTBOT_LOGS_DIR", "./var/certbot/logs"))


def build_issue_command(*, domains: list[str], cert_name: str, email: str, staging: bool,
                        dns_plugin: str | None = None, ini_path: str | None = None,
                        propagation_seconds: int = 60, force_renewal: bool = False) -> list[str]:
    cmd = [certbot_bin(), "certonly", "--non-interactive", "--agree-tos",
           "--cert-name", cert_name,
           "--config-dir", config_dirs()[0], "--work-dir", config_dirs()[1], "--logs-dir", config_dirs()[2],
           "--expand", "--keep-until-expiring"]
    if force_renewal:
        # lineage 已存在（如 Staging → Production 换环境重签 / 人工强制）：--keep-until-expiring 会直接跳过
        cmd.append("--force-renewal")
    # ACME 账户邮箱：未配置时按 certbot 规范无邮箱注册，不伪造地址（LE 会拒绝 admin@*.local 之类假邮箱）
    cmd += ["-m", email] if (email or "").strip() else ["--register-unsafely-without-email"]
    if staging:
        cmd.append("--staging")
    if dns_plugin:
        cmd += ["--" + dns_plugin, f"--{dns_plugin}-credentials", ini_path or "",
                f"--{dns_plugin}-propagation-seconds", str(propagation_seconds)]
        for d in domains:
            cmd += ["-d", d]     # 注意：必须空格分隔；-dX 紧贴形式会触发 certbot 5.x argparse 断言错误
        cmd += ["--preferred-challenges", "dns-01"]
    return cmd


def build_manual_issue_command(*, domains: list[str], cert_name: str, email: str, staging: bool,
                               auth_hook: str, cleanup_hook: str, force_renewal: bool = False) -> list[str]:
    """策略 B（内置 Hook 适配器）：certbot --manual + 平台的 dns-auth / dns-cleanup Hook 脚本。

    TXT 的创建 / 等待传播 / 清理由 Hook 内完成（docs/workflows 策略 B）；服务商经环境变量
    CSCM_DNS_PROVIDER_ID 传入（run(..., env=...) 注入，续期场景由 provider-map.json 兜底）。
    """
    cmd = [certbot_bin(), "certonly", "--non-interactive", "--agree-tos",
           "--cert-name", cert_name,
           "--config-dir", config_dirs()[0], "--work-dir", config_dirs()[1], "--logs-dir", config_dirs()[2],
           "--expand", "--keep-until-expiring", "--preferred-challenges", "dns-01",
           "--manual", "--manual-auth-hook", auth_hook, "--manual-cleanup-hook", cleanup_hook]
    if force_renewal:
        cmd.append("--force-renewal")   # lineage 已存在时避免 certbot「未到续期窗口」直接跳过
    cmd += ["-m", email] if (email or "").strip() else ["--register-unsafely-without-email"]
    if staging:
        cmd.append("--staging")
    for d in domains:
        cmd += ["-d", d]
    return cmd


def run(cmd: list[str], on_line=None, timeout: int = 840, env: dict | None = None) -> tuple[int, str]:
    """执行 certbot；逐行回调（已脱敏由调用方决定）；返回 (returncode, 合并输出)。
    Certbot 全局串行（docs/workflows 并发控制：cscm:lock:certbot，与 Certbot 自身锁文件兼容）。"""
    from apps.common.locks import LockBusy, certbot_lock

    lock = certbot_lock()
    try:
        lock.__enter__()
    except LockBusy as exc:
        raise ValueError(f"Certbot 正被其他任务占用（{exc.name}），请稍后重试") from exc
    try:
        return _run_locked(cmd, on_line, timeout, env=env)
    finally:
        lock.__exit__(None, None, None)


def _run_locked(cmd: list[str], on_line=None, timeout: int = 840, env: dict | None = None) -> tuple[int, str]:
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, bufsize=1, env=env)
    lines: list[str] = []
    try:
        for line in proc.stdout or []:
            line = line.rstrip()
            lines.append(line)
            if on_line:
                on_line(line)
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        lines.append("certbot 执行超时，已终止")
        proc.returncode = proc.returncode or 124
    return proc.returncode or 0, "\n".join(lines)


def lineage_dir(cert_name: str) -> Path:
    return Path(config_dirs()[0]) / "live" / cert_name


def quote(cmd: list[str]) -> str:
    return " ".join(shlex.quote(c) if " " in c else c for c in cmd)
