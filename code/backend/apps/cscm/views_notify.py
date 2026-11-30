"""通知渠道接口（docs/api.html 通知 · modules 通知配置）：CRUD + 测试发送 + 最近记录。"""
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.common.crypto import load_master_keys
from apps.common.exceptions import BizError, ParamInvalid
from apps.common.models import fill_audit_user
from apps.common.permissions import RbacPermission
from apps.common.response import ok, lt
from apps.cscm.models import NotificationChannel, NotificationLog
from apps.cscm.services.notify import LEVEL_ORDER, notify_channels


def channel_payload(c: NotificationChannel) -> dict:
    return {
        "id": c.id, "channelName": c.channel_name, "channelType": c.channel_type,
        "recipientsMasked": c.recipients_masked or "—",
        "minLevel": c.min_level, "enabled": c.enabled,
        "lastSentAt": lt(c.last_sent_at).strftime("%Y-%m-%d %H:%M") if c.last_sent_at else None,
        "lastResult": c.last_result or None,
        "remark": c.remark,
        "createTime": lt(c.create_time).strftime("%Y-%m-%d %H:%M"),
    }


class ChannelViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {
        "list": "notify:channel:manage", "create": "notify:channel:manage",
        "update": "notify:channel:manage", "destroy": "notify:channel:manage",
        "test": "notify:channel:test", "digest": "notify:channel:test", "routing": "notify:channel:manage",
    }

    def list(self, request):
        rows = [channel_payload(c) for c in NotificationChannel.objects.all().order_by("-id")]
        recent = NotificationLog.objects.order_by("-id")[:20]
        names = {c.id: c.channel_name for c in NotificationChannel.objects.all()}
        types = {c.id: c.channel_type for c in NotificationChannel.objects.all()}
        recent_rows = [{"id": l.id, "channelId": l.channel_id, "channelName": names.get(l.channel_id, f"渠道 #{l.channel_id}"),
                        "channelType": types.get(l.channel_id, ""), "subject": l.subject,
                        "status": l.status, "error": l.error_message or None,
                        "sentAt": lt(l.sent_at).strftime("%Y-%m-%d %H:%M:%S")} for l in recent]
        return Response(ok({"list": rows, "recentLogs": recent_rows, "routing": self._routing_rows()}))

    @staticmethod
    def _routing_rows() -> list:
        """告警路由规则（可编辑）：各级别配置的渠道类型 + 当前实际会命中的已启用渠道。"""
        from apps.cscm.services.notify import routing_rules

        rules = routing_rules()
        enabled = list(NotificationChannel.objects.filter(enabled=True))
        silence = {"CRITICAL": "同一对象 1 小时内合并", "WARN": "同一对象 4 小时内合并", "INFO": "仅站内，不推送"}
        return [{"level": level, "channels": rules[level], "silence": silence[level],
                 "activeChannels": [c.channel_type for c in enabled if c.channel_type in rules[level]
                                    and LEVEL_ORDER[level] >= LEVEL_ORDER.get(c.min_level, 0)]}
                for level in ("CRITICAL", "WARN", "INFO")]

    @action(detail=False, methods=["get", "put"], url_path="routing")
    def routing(self, request):
        """告警类型 → 渠道的路由规则（docs/api.html GET|PUT /channels/routing/，整体保存，写审计）。"""
        from apps.cscm.services.notify import save_routing

        if request.method == "GET":
            return Response(ok({"rules": self._routing_rows()}))
        body = request.data or {}
        rules = body.get("rules") or body
        if isinstance(rules, list):
            rules = {r.get("level"): r.get("channels") or [] for r in rules if isinstance(r, dict)}
        if not isinstance(rules, dict) or not all(k in ("CRITICAL", "WARN", "INFO") for k in rules):
            raise BizError(422, "SYS.PARAM_INVALID", "rules 须为 {CRITICAL|WARN|INFO: [渠道类型]} 结构")
        if not (rules.get("CRITICAL") or rules.get("WARN") or rules.get("INFO")):
            raise BizError(422, "SYS.PARAM_INVALID", "至少为一个级别配置渠道")
        save_routing(rules)
        return Response(ok({"rules": self._routing_rows()}, "NOTIFY.ROUTING_SAVED"))

    def create(self, request):
        body = request.data or {}
        for f, label in [("channelName", "名称"), ("channelType", "类型"),
                         ("config", "配置"), ("recipients", "接收人")]:
            # INAPP 站内渠道允许空配置；其余渠道必须提供凭证 JSON
            if body.get(f) is None or (f == "config" and body.get("channelType") != "INAPP" and not body.get("config")):
                raise ParamInvalid(message=f"{label}必填", errors=[{"field": f, "msgCode": "SYS.REQUIRED"}])
        keys = load_master_keys()
        c = NotificationChannel(
            channel_name=body["channelName"], channel_type=body["channelType"],
            config_ciphertext=body["config"],
            config_version=next(iter(keys)),
            recipients_masked=str(body["recipients"])[:250],
            min_level=body.get("minLevel") or "INFO",
            enabled=bool(body.get("enabled", True)), remark=body.get("remark", ""))
        fill_audit_user(c, request.user.id)
        c.save()
        return Response(ok(channel_payload(c)))

    def partial_update(self, request, pk=None):
        return self.update(request, pk)      # PATCH 与 PUT 等价（docs/api.html：PATCH 可改开关 / 备注）

    def update(self, request, pk=None):
        c = NotificationChannel.objects.filter(pk=pk).first()
        if not c:
            raise BizError(404, "SYS.NOT_FOUND", "通知渠道不存在")
        body = request.data or {}
        for f in ("channelName", "minLevel", "remark"):
            if f in body:
                setattr(c, {"channelName": "channel_name", "minLevel": "min_level"}.get(f, f), body[f])
        if body.get("recipients"):
            c.recipients_masked = str(body["recipients"])[:250]
        if "enabled" in body:
            c.enabled = bool(body["enabled"])
        if body.get("config"):                       # 留空表示不修改
            keys = load_master_keys()
            c.config_ciphertext = body["config"]
            c.config_version = next(iter(keys))
        fill_audit_user(c, request.user.id)
        c.save()
        return Response(ok(channel_payload(c)))

    def destroy(self, request, pk=None):
        c = NotificationChannel.objects.filter(pk=pk).first()
        if not c:
            raise BizError(404, "SYS.NOT_FOUND", "通知渠道不存在")
        c.mark_deleted(request.user.id)
        return Response(ok(None))

    @action(detail=True, methods=["post"])
    def test(self, request, pk=None):
        """测试发送（docs/modules：渠道测试发送）：失败同样写入通知记录并回传失败原因。"""
        c = NotificationChannel.objects.filter(pk=pk).first()
        if not c:
            raise BizError(404, "SYS.NOT_FOUND", "通知渠道不存在")
        if not c.enabled:
            NotificationLog.objects.create(channel_id=c.id, subject="CSCM 测试消息", status="FAILED",
                                           error_message="渠道未启用", sent_at=_now())
            c.last_sent_at, c.last_result = _now(), "FAILED"
            c.save(update_fields=["last_sent_at", "last_result", "update_time"])
            raise BizError(1001, "NOTIFY.CHANNEL_DISABLED", "请先启用该渠道并完成配置")
        from apps.cscm.services.notify import send_to_channel

        try:
            detail = send_to_channel(c, "CSCM 测试消息", "这是一条渠道测试消息，收到即表示配置有效。")
        except Exception as exc:  # noqa: BLE001 单渠道失败需落库并提示原因
            NotificationLog.objects.create(channel_id=c.id, subject="CSCM 测试消息", status="FAILED",
                                           error_message=str(exc)[:400], sent_at=_now())
            c.last_sent_at, c.last_result = _now(), "FAILED"
            c.save(update_fields=["last_sent_at", "last_result", "update_time"])
            raise BizError(1001, "NOTIFY.SEND_FAILED", f"发送失败：{str(exc)[:160]}") from exc
        c.last_sent_at = _now()
        c.last_result = "SUCCESS"
        c.save(update_fields=["last_sent_at", "last_result", "update_time"])
        NotificationLog.objects.create(channel_id=c.id, subject="CSCM 测试消息",
                                       status="SUCCESS", error_message=detail, sent_at=_now())
        return Response(ok({"status": "SUCCESS", "detail": detail}, "NOTIFY.TEST_SENT"))

    @action(detail=False, methods=["post"], url_path="digest")
    def digest(self, request):
        """发送每日告警汇总：聚合未处理告警后提交 NOTIFICATION 异步任务（按级别路由到已启用渠道）。"""
        from apps.cscm.models import Alert
        from apps.cscm.tasks.framework import submit

        open_alerts = Alert.objects.filter(status="OPEN")
        total = open_alerts.count()
        by_level = {lv: open_alerts.filter(level=lv).count() for lv in ("CRITICAL", "WARN", "INFO")}
        lines = [f"未处理告警 {total} 条：严重 {by_level['CRITICAL']} · 警告 {by_level['WARN']} · 提示 {by_level['INFO']}"]
        for a in open_alerts.order_by("-level", "-id")[:10]:
            lines.append(f"[{a.level}] {a.title}")
        subject = f"每日告警汇总（{total} 条未处理）"
        t = submit("NOTIFICATION", "每日告警汇总", params={"level": "INFO", "subject": subject, "body": "\n".join(lines)},
                   trigger="manual", user=request.user)
        return Response(ok({"taskId": t.id, "taskNo": t.task_no, "openAlerts": total}))

def _now():
    from django.utils import timezone

    return timezone.now()
