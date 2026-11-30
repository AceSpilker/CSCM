"""通知渠道接口（docs/api.html 通知 · modules 通知配置）：CRUD + 测试发送 + 最近记录。"""
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.common.crypto import load_master_keys
from apps.common.exceptions import BizError, ParamInvalid
from apps.common.models import fill_audit_user
from apps.common.permissions import RbacPermission
from apps.common.response import ok
from apps.cscm.models import NotificationChannel, NotificationLog
from apps.cscm.services.notify import notify_channels


def channel_payload(c: NotificationChannel) -> dict:
    return {
        "id": c.id, "channelName": c.channel_name, "channelType": c.channel_type,
        "recipientsMasked": c.recipients_masked or "—",
        "minLevel": c.min_level, "enabled": c.enabled,
        "lastSentAt": c.last_sent_at.strftime("%Y-%m-%d %H:%M") if c.last_sent_at else None,
        "lastResult": c.last_result or None,
        "remark": c.remark,
        "createTime": c.create_time.strftime("%Y-%m-%d %H:%M"),
    }


class ChannelViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {
        "list": "notify:channel:manage", "create": "notify:channel:manage",
        "update": "notify:channel:manage", "destroy": "notify:channel:manage",
        "test": "notify:channel:test",
    }

    def list(self, request):
        rows = [channel_payload(c) for c in NotificationChannel.objects.all().order_by("-id")]
        recent = NotificationLog.objects.order_by("-id")[:20]
        recent_rows = [{"id": l.id, "channelId": l.channel_id, "subject": l.subject,
                        "status": l.status, "error": l.error_message or None,
                        "sentAt": l.sent_at.strftime("%Y-%m-%d %H:%M:%S")} for l in recent]
        return Response(ok({"list": rows, "recentLogs": recent_rows}))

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

    def update(self, request, pk=None):
        c = NotificationChannel.objects.filter(pk=pk).first()
        if not c:
            raise BizError(404, "SYS.NOT_FOUND", "通知渠道不存在")
        body = request.data or {}
        for f in ("channelName", "minLevel", "remark"):
            if f in body:
                setattr(c, {"channelName": "channel_name", "minLevel": "min_level"}.get(f, f), body[f])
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
        """测试发送（docs/modules：渠道测试发送）。"""
        c = NotificationChannel.objects.filter(pk=pk).first()
        if not c:
            raise BizError(404, "SYS.NOT_FOUND", "通知渠道不存在")
        from apps.cscm.services.notify import send_to_channel

        detail = send_to_channel(c, "CSCM 测试消息", "这是一条渠道测试消息，收到即表示配置有效。")
        c.last_sent_at = _now()
        c.last_result = "SUCCESS"
        c.save(update_fields=["last_sent_at", "last_result", "update_time"])
        NotificationLog.objects.create(channel_id=c.id, subject="CSCM 测试消息",
                                       status="SUCCESS", error_message=detail, sent_at=_now())
        return Response(ok({"status": "SUCCESS", "detail": detail}, "NOTIFY.TEST_SENT"))


def _now():
    from django.utils import timezone

    return timezone.now()
