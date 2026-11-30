"""通知发送（docs/workflows.html 通知与渠道）：EMAIL / WECOM / DINGTALK / TELEGRAM / INAPP。

凭证（SMTP 参数 / Webhook / Bot Token）AES-GCM 解密后只在发送瞬间使用；
每个渠道失败不影响其他渠道（docs：单渠道失败 → ssl_notification_log 记 FAILED）。
"""
import json
import logging
import smtplib
from email.mime.text import MIMEText
from email.utils import formataddr

import httpx

from apps.common.crypto import SecretBox
from apps.cscm.models import NotificationChannel, NotificationLog

logger = logging.getLogger("apps.cscm.notify")
LEVEL_ORDER = {"INFO": 0, "WARN": 1, "CRITICAL": 2}


def decrypt_config(channel: NotificationChannel) -> dict:
    raw = SecretBox.decrypt(channel.config_ciphertext,
                            aad=f"ssl_notification_channel:config_ciphertext:{channel.pk}")
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"渠道配置 JSON 非法：{exc}") from exc


def send_email(config: dict, subject: str, body: str) -> str:
    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = formataddr(("CSCM", config.get("from", config["username"])))
    msg["To"] = ", ".join(config["recipients"])
    with smtplib.SMTP(config["host"], int(config.get("port", 465)),
                      timeout=15) as smtp:
        if int(config.get("port", 465)) == 465:
            smtp.starttls()
        smtp.login(config["username"], config["password"])
        smtp.sendmail(config.get("from", config["username"]), config["recipients"], msg.as_string())
    return f"已发送至 {', '.join(config['recipients'])}"


def send_wecom(config: dict, subject: str, body: str) -> str:
    res = httpx.post(config["webhook"], json={
        "msgtype": "text", "text": {"content": f"[CSCM] {subject}\n{body}"[:2000]}}, timeout=15)
    ok = res.status_code == 200 and res.json().get("errcode") == 0
    if not ok:
        raise ValueError(f"企业微信返回异常：{res.text[:200]}")
    return "企业微信已推送"


def send_dingtalk(config: dict, subject: str, body: str) -> str:
    res = httpx.post(config["webhook"], json={
        "msgtype": "text", "text": {"content": f"[CSCM] {subject}\n{body}"[:2000]}}, timeout=15)
    if res.status_code != 200 or res.json().get("errcode") != 0:
        raise ValueError(f"钉钉返回异常：{res.text[:200]}")
    return "钉钉已推送"


def send_telegram(config: dict, subject: str, body: str) -> str:
    res = httpx.post(
        f"https://api.telegram.org/bot{config['botToken']}/sendMessage",
        json={"chat_id": config["chatId"], "text": f"[CSCM] {subject}\n{body}"[:4000]}, timeout=15)
    if res.status_code != 200 or not res.json().get("ok"):
        raise ValueError(f"Telegram 返回异常：{res.text[:200]}")
    return "Telegram 已推送"


SENDERS = {"EMAIL": send_email, "WECOM": send_wecom, "DINGTALK": send_dingtalk, "TELEGRAM": send_telegram}


def send_to_channel(channel: NotificationChannel, subject: str, body: str) -> str:
    """按类型分发发送；返回结果描述，失败抛异常（调用方记 FAILED）。"""
    if channel.channel_type == "INAPP":
        return "站内通知已记录"
    sender = SENDERS.get(channel.channel_type)
    if not sender:
        raise ValueError(f"未知渠道类型：{channel.channel_type}")
    return sender(decrypt_config(channel), subject, body)


ROUTING_KEYS = {"CRITICAL": "notify.routing.critical", "WARN": "notify.routing.warn", "INFO": "notify.routing.info"}
ROUTING_DEFAULTS = {"CRITICAL": ["INAPP", "WECOM", "EMAIL"], "WARN": ["INAPP", "WECOM"], "INFO": ["INAPP"]}


def routing_rules() -> dict:
    """告警级别 → 渠道类型列表（docs/modules.html：严重 → 站内 + 企业微信 + 邮件；警告 → 站内 + 企业微信；提示 → 仅站内）。
    可在通知配置页整体修改，持久化到 sys_config 的 notify.routing.* 键。"""
    from apps.system.models import Config

    out = {}
    for level, key in ROUTING_KEYS.items():
        raw = Config.objects.filter(key=key).values_list("value", flat=True).first()
        out[level] = [x.strip().upper() for x in (raw or "").split(",") if x.strip()] or list(ROUTING_DEFAULTS[level])
    return out


def save_routing(rules: dict) -> dict:
    from apps.system.models import Config

    for level, key in ROUTING_KEYS.items():
        types = [str(x).strip().upper() for x in (rules.get(level) or []) if str(x).strip()]
        types = [t for t in types if t in ("EMAIL", "WECOM", "DINGTALK", "TELEGRAM", "INAPP")]
        cfg, created = Config.objects.get_or_create(key=key, defaults={"name": f"告警路由 · {level}", "value": "", "is_builtin": True})
        if created or not cfg.is_builtin:
            cfg.is_builtin = True
        cfg.value = ",".join(types)
        cfg.save(update_fields=["value", "is_builtin", "update_time"])
    return routing_rules()


def notify_channels(*, level: str, subject: str, body: str, alert_id=None) -> dict:
    """按路由规则（级别 → 渠道类型）与渠道 min_level 路由全部启用渠道：INFO < WARN < CRITICAL。"""
    results = []
    allowed_types = set(routing_rules().get(level, ROUTING_DEFAULTS["INFO"]))
    for channel in NotificationChannel.objects.filter(enabled=True):
        if channel.channel_type not in allowed_types:
            continue
        if LEVEL_ORDER.get(level, 0) < LEVEL_ORDER.get(channel.min_level, 0):
            continue
        status, detail = "SUCCESS", ""
        try:
            detail = send_to_channel(channel, subject, body)
        except Exception as exc:  # noqa: BLE001 单渠道失败不影响其他（docs）
            status, detail = "FAILED", str(exc)[:400]
            logger.warning("notify %s failed: %s", channel.channel_name, exc)
        NotificationLog.objects.create(
            channel_id=channel.id, alert_id=alert_id, subject=subject[:250],
            status=status, error_message=detail, sent_at=timezone_now())
        results.append({"channel": channel.channel_name, "status": status, "detail": detail})
    return results


def timezone_now():
    from django.utils import timezone

    return timezone.now()
