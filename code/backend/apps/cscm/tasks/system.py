"""系统维护任务（docs/backend.html 任务清单 system.clean_retention · system.backup）。

backup：每日备份数据库（mysqldump，不可用时退回 dumpdata）与 Certbot 目录（含私钥，必须加密），
输出到 CSCM_BACKUP_DIR，保留最近 7 份；备份文件含密文凭证与私钥，仍须按敏感数据保管。
"""
import os
import shutil
import subprocess
from datetime import timedelta
from pathlib import Path

from celery import shared_task, current_app
from django.conf import settings
from django.core.management import call_command
from django.utils import timezone

KEEP_BACKUPS = 7
# 追加型日志表不进 dumpdata（体量大且可由保留期清理重建），其余业务表全量导出
DUMP_EXCLUDE = ["sessions", "django_celery_results", "system.OperationLog", "system.LoginLog",
                "cscm.TaskLog", "cscm.HealthCheck", "cscm.NotificationLog"]


def backup_dir() -> Path:
    raw = os.environ.get("CSCM_BACKUP_DIR", getattr(settings, "CSCM_BACKUP_DIR", "./var/backups"))
    p = Path(raw)
    if not p.is_absolute():
        p = Path(settings.BASE_DIR) / raw
    p.mkdir(parents=True, exist_ok=True)
    try:
        p.chmod(0o700)
    except OSError:
        pass
    return p


def _backup_key() -> Path:
    """备份加密口令文件（独立于主密钥，0600）；首次使用时生成。"""
    keys = Path(settings.BASE_DIR) / "var" / "keys"
    keys.mkdir(parents=True, exist_ok=True)
    kf = keys / "backup.key"
    if not kf.exists():
        import secrets

        kf.write_text(secrets.token_hex(32))
        kf.chmod(0o600)
    return kf


def _openssl_encrypt(src: Path, dst: Path) -> bool:
    if not shutil.which("openssl"):
        return False
    cmd = ["openssl", "enc", "aes-256-cbc", "-salt", "-pbkdf2", "-iter", "200000", "-pass", f"file:{_backup_key()}",
           "-in", str(src), "-out", str(dst)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(f"openssl enc 失败：{r.stderr[:200]}")
    return True


def _dump_database(dst: Path) -> str:
    db = settings.DATABASES["default"]
    if db.get("ENGINE", "").endswith("mysql") and shutil.which("mysqldump"):
        cmd = ["mysqldump", f"--host={db.get('HOST') or '127.0.0.1'}", f"--port={db.get('PORT') or 3306}",
               f"--user={db['USER']}", f"--password={db['PASSWORD']}", "--single-transaction", "--routines", "--triggers",
               db["NAME"]]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
        if r.returncode == 0:
            dst.write_text(r.stdout, encoding="utf-8")
            return "mysqldump"
    with open(dst, "w", encoding="utf-8") as f:
        call_command("dumpdata", exclude=DUMP_EXCLUDE, indent=0, stdout=f)
    return "dumpdata"


@shared_task(name="cscm.tasks.system.backup")
def backup():
    """每日备份（docs/database-ops 数据保留策略 · security.html 备份与恢复）。"""
    stamp = timezone.localtime().strftime("%Y%m%d-%H%M%S")
    out = backup_dir()
    db_file = out / f"cscm-db-{stamp}.sql"
    method = _dump_database(db_file)
    created = [db_file.name]
    # Certbot 目录（证书 / 私钥 / 账户密钥）：打包后加密，明文包用完即删
    certbot_dir = os.environ.get("CSCM_CERTBOT_CONFIG_DIR", "./var/certbot/config")
    cdir = Path(certbot_dir) if Path(certbot_dir).is_absolute() else Path(settings.BASE_DIR) / certbot_dir
    if cdir.exists() and any(cdir.iterdir()):
        plain = out / f".certbot-{stamp}.tar.gz"
        enc = out / f"cscm-certbot-{stamp}.tar.gz.enc"
        subprocess.run(["tar", "-czf", str(plain), "-C", str(cdir.parent), cdir.name], capture_output=True, timeout=600)
        if not _openssl_encrypt(plain, enc):
            enc.write_bytes(plain.read_bytes())       # 无 openssl：退化为未加密（文件目录已 0700），并在结果中标注
            method += "+certbot-PLAIN"
        else:
            method += "+certbot-encrypted"
        plain.unlink(missing_ok=True)
        created.append(enc.name)
    # 保留最近 N 份（按文件名时间戳排序）
    files = sorted(p for p in out.iterdir() if p.is_file() and not p.name.startswith("."))
    removed = 0
    for old in files[:-KEEP_BACKUPS * 2]:
        old.unlink()
        removed += 1
    return {"method": method, "files": created, "removed": removed, "dir": str(out)}


@shared_task(name="cscm.tasks.system.check_stuck")
def check_stuck():
    """每 10 分钟：RUNNING 超过硬超时 2 倍仍未结束的任务视为 Worker 异常退出，标记 FAILED 等待人工重试。"""
    from apps.cscm.models import SslTask
    from apps.cscm.tasks.framework import TASK_TYPES, append_log

    stuck = SslTask.objects.filter(task_status="RUNNING", start_time__lt=timezone.now() - timedelta(hours=2))
    n = 0
    for t in stuck:
        hard = TASK_TYPES.get(t.task_type, ("", "", 0, 3600, 0))[3]
        if t.start_time and t.start_time < timezone.now() - timedelta(seconds=hard * 2):
            t.task_status, t.end_time, t.error_message = "FAILED", timezone.now(), "任务长时间无响应（Worker 可能异常退出），已标记失败，可人工重试"
            t.error_code = "TASK.STUCK"
            t.save(update_fields=["task_status", "end_time", "error_message", "error_code", "update_time"])
            append_log(t.id, "任务超时无响应，标记为 FAILED", level="ERROR")
            n += 1
    return {"stuck": n}
