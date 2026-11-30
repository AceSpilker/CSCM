"""告警领域服务（docs/database-ops.html ssl_alert · docs/workflows 告警生命周期 · docs/modules.html 告警记录）。

- 去重：dedupe_key = 类型:对象类型:对象ID，未关闭的同类告警只累加 repeat_count 与 last_seen_at；
- 静默：同类告警推送间隔不少于静默窗口（CRITICAL 1 小时 / WARN 4 小时，可配置）；已确认（ACKNOWLEDGED）的告警不再重复推送；
- 恢复：对象恢复正常 → RESOLVED，并发送一次恢复通知（按原渠道路由）。
Web 与 Worker 共用，不感知 HTTP。
"""
from django.db.models import Max
from django.utils import timezone

from apps.cscm.models import Alert

SILENCE_MINUTES = {"CRITICAL": ("alert.silence.critical_minutes", 60), "WARN": ("alert.silence.warn_minutes", 240), "INFO": ("alert.silence.info_minutes", 240)}


def _silence_window(level: str):
    from apps.system.models import Config

    key, default = SILENCE_MINUTES.get(level, SILENCE_MINUTES["INFO"])
    try:
        v = int((Config.objects.filter(key=key).values_list("value", flat=True).first() or "").strip() or default)
    except (TypeError, ValueError):
        v = default
    return v


def _next_alert_no(today: str) -> str:
    last = Alert.all_objects.filter(alert_no__startswith=f"A-{today}-").aggregate(m=Max("alert_no"))["m"]
    seq = int(last.rsplit("-", 1)[-1]) if last else 0
    return f"A-{today}-{seq + 1:04d}"


def _notify(alert: Alert, *, subject: str, body: str, level: str):
    """按路由规则投递通知（异步任务）；投递失败不影响告警本身。"""
    try:
        from apps.cscm.tasks.framework import submit

        submit("NOTIFICATION", f"告警通知 {alert.alert_no}",
               params={"alertId": alert.id, "level": level, "subject": subject, "body": body}, trigger="system")
    except Exception:  # noqa: BLE001
        pass


def raise_alert(dedupe_type: str, object_type: str, object_id, level: str, title: str, content: str) -> Alert:
    """监控任务发现问题：新建或累加告警，并按静默窗口决定是否推送。"""
    dedupe = f"{dedupe_type}:{object_type}:{object_id}"
    now = timezone.now()
    alert = Alert.all_objects.filter(dedupe_key=dedupe, status__in=("OPEN", "ACKNOWLEDGED")).first()
    if alert:
        alert.repeat_count += 1
        alert.last_seen_at = now
        alert.level, alert.title, alert.content = level, title, content
        should_notify = alert.status == "OPEN" and (not alert.silenced_until or alert.silenced_until <= now)
        if should_notify:
            alert.silenced_until = now + timezone.timedelta(minutes=_silence_window(level))
        alert.save(update_fields=["repeat_count", "last_seen_at", "level", "title", "content", "silenced_until", "update_time"])
        if should_notify:
            _notify(alert, subject=f"[{level}] {title}（重复 {alert.repeat_count} 次）", body=content, level=level)
        return alert
    alert = Alert.objects.create(
        alert_no=_next_alert_no(timezone.localdate().strftime("%Y%m%d")), alert_type=dedupe_type, level=level,
        title=title, content=content, object_type=object_type, object_id=object_id or 0,
        dedupe_key=dedupe, status="OPEN", first_seen_at=now, last_seen_at=now,
        silenced_until=now + timezone.timedelta(minutes=_silence_window(level)))
    _notify(alert, subject=title, body=content, level=level)
    return alert


def resolve_alerts(dedupe_type: str, object_type: str, object_id, keep_types=("CERT_EXPIRED",), *, notify: bool = True) -> int:
    """对象恢复正常：自动置为 RESOLVED，并发送一次恢复通知。"""
    open_ones = Alert.all_objects.filter(
        dedupe_key__startswith=f"{dedupe_type}:{object_type}:{object_id}", status__in=("OPEN", "ACKNOWLEDGED"))
    n = 0
    for a in open_ones:
        if a.alert_type in keep_types and a.alert_type != dedupe_type:
            continue                      # 已过期的独立告警不因级别改善而误关
        a.status, a.resolved_at = "RESOLVED", timezone.now()
        a.save(update_fields=["status", "resolved_at", "update_time"])
        if notify:
            _notify(a, subject=f"[恢复] {a.title}", body=f"对象已恢复正常。\n首次发生：{timezone.localtime(a.first_seen_at):%Y-%m-%d %H:%M:%S}\n最近发生：{timezone.localtime(a.last_seen_at):%Y-%m-%d %H:%M:%S}\n重复次数：{a.repeat_count}", level="INFO")
        n += 1
    return n


def mark_server_hostkey_error(server, detail: str):
    """Host Key 指纹不符（docs/workflows 异常处理矩阵）：服务器置 ERROR、CRITICAL 告警、停止一切部署直到人工重新确认指纹。"""
    from apps.cscm.errors import HOST_KEY_MISMATCH

    server.status = "ERROR"
    server.error_message = f"Host Key 指纹与登记值不一致：{detail}"[:2000]
    server.ssh_status = "OFFLINE"
    server.save(update_fields=["status", "error_message", "ssh_status", "update_time"])
    raise_alert("HOST_KEY_MISMATCH", "server", server.id, "CRITICAL",
                f"{server.server_name} Host Key 指纹不匹配，连接被拒绝",
                f"{server.host}:{server.ssh_port} {server.error_message}。为防止中间人攻击，已停止对该服务器的一切部署，请带外核实后重新登记指纹。")
    return HOST_KEY_MISMATCH
