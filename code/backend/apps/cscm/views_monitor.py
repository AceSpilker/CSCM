"""监控告警接口（docs/api.html 监控与告警）：到期看板 / HTTPS 检查 / 服务器监控 / 告警 / 仪表盘。"""
from django.db.models import Count, Q
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.common.exceptions import BizError
from apps.common.permissions import RbacPermission
from apps.common.response import ok
from apps.cscm.models import Alert, Certificate, Deployment, DnsProvider, Domain, HealthCheck, SslTask, Server
from apps.cscm.tasks.framework import submit

DT = "%Y-%m-%d %H:%M:%S"


def _cert_row(c: Certificate) -> dict:
    days = (c.not_after.date() - timezone.localdate()).days if c.not_after else None
    level_text = {"NORMAL": "正常", "REMIND": "提醒", "WARN": "警告", "CRITICAL": "严重警告",
                  "EXPIRED": "已过期"}.get(c.expiry_level, c.expiry_level or "—")
    return {"id": c.id, "certificateName": c.certificate_name, "primaryDomain": c.primary_domain,
            "serverId": c.server_id, "notAfter": c.not_after.strftime("%Y-%m-%d") if c.not_after else None,
            "days": days, "level": c.expiry_level or "NORMAL", "levelText": level_text,
            "autoRenew": c.auto_renew, "status": c.status,
            "lastRenew": c.last_renew_time.strftime(DT) if c.last_renew_time else None}


class MonitorExpiryView(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {"list": "monitor:alert:view"}

    def list(self, request):
        today = timezone.localdate()
        certs = list(Certificate.objects.exclude(status="ARCHIVED").order_by("not_after"))
        buckets = {"normal": 0, "remind": 0, "warn": 0, "critical": 0, "expired": 0}
        attention = []
        for c in certs:
            level = c.expiry_level or _level_of(c, today)
            buckets_key = {"NORMAL": "normal", "REMIND": "remind", "WARN": "warn",
                           "CRITICAL": "critical", "EXPIRED": "expired"}.get(level)
            if buckets_key:
                buckets[buckets_key] += 1
            if level in ("REMIND", "WARN", "CRITICAL", "EXPIRED"):
                attention.append(_cert_row(c))
        return Response(ok({
            "buckets": [
                {"key": "normal", "label": "正常（>30 天）", "sub": "暂无到期风险", "count": buckets["normal"]},
                {"key": "remind", "label": "15–30 天到期", "sub": "提醒 · 已通知", "count": buckets["remind"]},
                {"key": "warn", "label": "7–14 天到期", "sub": "警告 · 已通知", "count": buckets["warn"]},
                {"key": "critical", "label": "1–6 天到期", "sub": "严重警告 · 已通知", "count": buckets["critical"]},
                {"key": "expired", "label": "已过期", "sub": "需立即处理 · 已通知", "count": buckets["expired"]},
            ],
            "attention": attention,
            "rules": [["> 30 天", "正常", "不通知"], ["15–30 天", "提醒", "WARN"],
                      ["7–14 天", "警告", "WARN"], ["1–6 天", "严重警告", "CRITICAL"]],
            "total": len(certs),
        }))

    @action(detail=False, methods=["post"])
    def scan(self, request):
        """立即扫描（同步执行，秒级完成；结果直接返回）。"""
        from apps.cscm.tasks.jobs import _scan_expiry

        changed = _scan_expiry()
        return Response(ok(changed))


def _level_of(c: Certificate, today):
    if c.not_after is None:
        return "NORMAL"
    days = (c.not_after.date() - today).days
    if days < 0:
        return "EXPIRED"
    if days <= 7:
        return "CRITICAL"
    if days <= 15:
        return "WARN"
    if days <= 30:
        return "REMIND"
    return "NORMAL"


class MonitorHttpsView(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {"list": "monitor:alert:view", "check": "monitor:alert:view"}

    def list(self, request):
        rows = []
        for c in Certificate.objects.filter(status="ACTIVE").exclude(deployed_version=""):
            latest = HealthCheck.objects.filter(certificate_id=c.id, check_type="https").order_by("-id").first()
            rows.append({
                "id": c.id, "domain": c.primary_domain, "certId": c.id,
                "serverHost": Server.all_objects.filter(id=c.server_id).values_list("host", flat=True).first() or "",
                "result": latest.result if latest else "—",
                "error": latest.error_message or None,
                "checkTime": latest.check_time.strftime(DT) if latest else None,
            })
        if q := request.query_params.get("search", "").strip():
            rows = [r for r in rows if q in r["domain"]]
        return Response(ok(rows))

    @action(detail=False, methods=["post"])
    def check(self, request):
        task = submit("HTTPS_CHECK", "HTTPS 健康检查（手动）", trigger="manual", user=request.user,
                      dedupe_keys=(("certificate_id", None),))
        return Response(ok({"taskId": task.id, "taskNo": task.task_no}, "TASK.ACCEPTED"), status=202)


class MonitorAlertViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {
        "list": "monitor:alert:view", "ack": "monitor:alert:ack", "silence": "monitor:alert:silence",
    }

    def list(self, request):
        qs = Alert.all_objects.all().order_by("-last_seen_at")
        qp = request.query_params
        if qp.get("status"):
            qs = qs.filter(status=qp["status"])
        elif qp.get("tab") == "OPEN":
            qs = qs.filter(status="OPEN")
        elif qp.get("tab") == "ACK":
            qs = qs.filter(status="ACKNOWLEDGED")
        elif qp.get("tab") == "RESOLVED":
            qs = qs.filter(status="RESOLVED")
        if q := qp.get("search", "").strip():
            qs = qs.filter(Q(title__icontains=q) | Q(content__icontains=q) | Q(dedupe_key__icontains=q))
        page = _paginate(request, qs)
        data = [{"id": a.id, "alertNo": a.alert_no, "type": a.alert_type, "level": a.level,
                 "title": a.title, "content": a.content,
                 "objectType": a.object_type, "objectId": a.object_id,
                 "status": a.status, "repeat": a.repeat_count,
                 "firstSeen": a.first_seen_at.strftime(DT), "lastSeen": a.last_seen_at.strftime(DT),
                 "ackedBy": a.acked_by or None, "resolvedAt": a.resolved_at.strftime(DT) if a.resolved_at else None,
                 "silencedUntil": a.silenced_until.strftime(DT) if a.silenced_until else None}
                for a in page[0]]
        return Response(ok({"list": data, "total": page[1], "page": page[2], "page_size": page[3]}))

    @action(detail=True, methods=["post"])
    def ack(self, request, pk=None):
        """确认（ACKNOWLEDGED）或恢复关闭（RESOLVED）。"""
        a = Alert.all_objects.filter(pk=pk).first()
        if not a:
            raise BizError(404, "SYS.NOT_FOUND", "告警不存在")
        action_type = (request.data or {}).get("action", "ack")
        if action_type == "resolve":
            a.status, a.resolved_at = "RESOLVED", timezone.now()
        else:
            a.status, a.acked_by = "ACKNOWLEDGED", getattr(request.user, "username", "")
            a.acked_at = timezone.now()
        a.save(update_fields=["status", "acked_by", "acked_at", "resolved_at", "update_time"])
        return Response(ok({"id": a.id, "status": a.status}))

    @action(detail=True, methods=["post"])
    def silence(self, request, pk=None):
        minutes = int((request.data or {}).get("minutes") or 240)
        a = Alert.all_objects.filter(pk=pk).first()
        if not a:
            raise BizError(404, "SYS.NOT_FOUND", "告警不存在")
        a.silenced_until = timezone.now() + timezone.timedelta(minutes=minutes)
        a.save(update_fields=["silenced_until", "update_time"])
        return Response(ok({"id": a.id, "silencedUntil": a.silenced_until.strftime(DT)}))


class DashboardView(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {"list": "dashboard:overview:view"}

    def list(self, request):
        servers = list(Server.objects.all())
        certs = list(Certificate.objects.exclude(status="ARCHIVED"))
        today = timezone.localdate()
        by_level = {"NORMAL": 0, "REMIND": 0, "WARN": 0, "CRITICAL": 0, "EXPIRED": 0}
        expiring30 = 0
        for c in certs:
            level = c.expiry_level or _level_of(c, today)
            if level in by_level:
                by_level[level] += 1
            if level in ("REMIND", "WARN", "CRITICAL"):
                expiring30 += 1
        failed = SslTask.objects.filter(task_status="FAILED").count()
        open_alerts = Alert.all_objects.filter(status="OPEN").count()
        recent_tasks = SslTask.objects.order_by("-id")[:6]
        recent_deploys = Deployment.all_objects.order_by("-id")[:6]
        # 近 14 天任务柱状（成功 / 失败）
        from datetime import timedelta

        bars = []
        for i in range(13, -1, -1):
            day = today - timedelta(days=i)
            ok_n = SslTask.objects.filter(task_status="SUCCESS", create_time__date=day).count()
            bad_n = SslTask.objects.filter(task_status="FAILED", create_time__date=day).count()
            bars.append([ok_n, bad_n])
        trend = []
        for w in range(13):
            start = today + timedelta(days=7 * w)
            end = start + timedelta(days=6)
            n = sum(1 for c in certs if c.not_after and start <= c.not_after.date() <= end)
            trend.append({"week": f"{start.month}/{start.day}", "count": n})
        return Response(ok({
            "servers": {"total": len(servers),
                        "online": sum(1 for s in servers if s.ssh_status == "ONLINE")},
            "domains": Domain.objects.count(),
            "providers": DnsProvider.objects.count(),
            "certs": {"total": len(certs), "levels": by_level, "expiring30": expiring30,
                      "autoRenew": sum(1 for c in certs if c.auto_renew)},
            "failedTasks": failed, "openAlerts": open_alerts,
            "recentTasks": [{"id": t.id, "taskNo": t.task_no, "taskName": t.task_name,
                             "taskStatus": t.task_status,
                             "createTime": t.create_time.strftime(DT)} for t in recent_tasks],
            "recentDeployments": [{"id": d.id, "deployNo": d.deploy_no, "deployStatus": d.deploy_status,
                                   "version": d.release_version,
                                   "deployTime": d.deploy_time.strftime(DT) if d.deploy_time else None} for d in recent_deploys],
            "taskBars": bars, "trend": trend,
        }))


def _paginate(request, qs):
    from rest_framework.pagination import PageNumberPagination

    p = PageNumberPagination()
    p.page_size_query_param = "page_size"
    items = p.paginate_queryset(qs, request)
    return items, p.page.paginator.count, p.page.number, p.get_page_size(request)
