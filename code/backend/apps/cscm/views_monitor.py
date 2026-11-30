"""监控告警接口（docs/api.html 监控与告警）：到期看板 / HTTPS 检查 / 服务器监控 / 告警 / 仪表盘。"""
from django.db.models import Count, Max, Q
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.common.exceptions import BizError
from apps.common.permissions import RbacPermission
from apps.common.response import lt, ok
from apps.cscm.models import Alert, Certificate, Deployment, DnsProvider, Domain, HealthCheck, SslTask, Server
from apps.cscm.tasks.framework import accepted, submit

DT = "%Y-%m-%d %H:%M:%S"


def _cert_row(c: Certificate, server=None, last_renew_status=None, level: str | None = None) -> dict:
    """level：调用方按当前日期实时算出的级别（库内 expiry_level 由每日扫描写入，可能滞后一天）。"""
    from apps.cscm.services.expiry import LEVEL_LABEL, remaining_days

    days = remaining_days(c.not_after)
    level = level or c.expiry_level or "NORMAL"
    level_text = LEVEL_LABEL.get(level, level or "—")
    server = server or (Server.all_objects.filter(id=c.server_id).first() if c.server_id else None)
    return {"id": c.id, "certificateName": c.certificate_name, "primaryDomain": c.primary_domain,
            "serverId": c.server_id, "serverName": server.server_name if server else "—",
            "serverHost": f"{server.host}:{server.ssh_port}" if server else "—",
            "notAfter": lt(c.not_after).strftime("%Y-%m-%d") if c.not_after else None,
            "days": days, "level": level, "levelText": level_text,
            "autoRenew": c.auto_renew, "status": c.status, "lastRenewStatus": last_renew_status,
            "lastRenew": lt(c.last_renew_time).strftime(DT) if c.last_renew_time else None}


def _weekly_trend(certs, today, weeks: int = 13) -> list[dict]:
    """未来 N 周到期分布（仪表盘 / 到期监控共用）。"""
    from datetime import timedelta

    trend = []
    for w in range(weeks):
        start = today + timedelta(days=7 * w)
        end = start + timedelta(days=6)
        n = sum(1 for c in certs if c.not_after and start <= c.not_after.date() <= end)
        trend.append({"week": f"{start.month}/{start.day}", "count": n, "hot": w < 2})
    return trend


class MonitorExpiryView(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {"list": "monitor:alert:view"}

    def list(self, request):
        from datetime import timedelta

        from apps.cscm.models import SslTask

        today = timezone.localdate()
        from apps.cscm.services.expiry import ATTENTION, expiry_level

        certs = list(Certificate.objects.exclude(status="ARCHIVED").order_by("not_after"))
        servers = {x.id: x for x in Server.all_objects.filter(id__in=[c.server_id for c in certs])}
        renew_status = {}
        for t in SslTask.objects.filter(task_type="CERT_RENEW", certificate_id__in=[c.id for c in certs]).order_by("-id"):
            renew_status.setdefault(t.certificate_id, t.task_status)
        buckets = {"normal": 0, "remind": 0, "warn": 0, "critical": 0, "expired": 0}
        attention = []
        others = {"PENDING": 0, "ERROR": 0, "NODATE": 0}
        for c in certs:
            if c.status == "PENDING" or c.status == "ERROR":
                others[c.status] += 1   # 申请中 / 异常不参与到期区间统计（docs：PENDING 时级别为空）
                continue
            level = expiry_level(c.not_after, today)
            if not level:
                others["NODATE"] += 1    # ACTIVE 但尚无有效期（元数据缺失），需人工处理，不计入区间
                continue
            buckets_key = {"NORMAL": "normal", "REMIND": "remind", "WARN": "warn",
                           "CRITICAL": "critical", "EXPIRED": "expired"}[level]
            buckets[buckets_key] += 1
            if level in ATTENTION or level == "EXPIRED":
                attention.append(_cert_row(c, servers.get(c.server_id), renew_status.get(c.id), level))
        scan_run = SslTask.all_objects.aggregate(t=Max("create_time"))["t"]
        return Response(ok({
            "buckets": [
                {"key": "normal", "label": "正常（>30 天）", "sub": "暂无到期风险", "count": buckets["normal"]},
                {"key": "remind", "label": "15–30 天到期", "sub": "提醒 · 已通知", "count": buckets["remind"]},
                {"key": "warn", "label": "7–14 天到期", "sub": "警告 · 已通知", "count": buckets["warn"]},
                {"key": "critical", "label": "1–6 天到期", "sub": "严重警告 · 已通知", "count": buckets["critical"]},
                {"key": "expired", "label": "已过期", "sub": "需立即处理 · 已通知", "count": buckets["expired"]},
            ],
            "attention": attention,
            "trend": _weekly_trend(certs, today),
            "rules": [["> 30 天", "正常", "不通知"], ["15–30 天", "提醒", "WARN"],
                      ["7–14 天", "警告", "WARN"], ["1–6 天", "严重警告", "CRITICAL"], ["已过期", "已过期", "CRITICAL"]],
            "total": sum(buckets.values()),
            "others": others,
            "lastScanAt": lt(scan_run).strftime(DT) if scan_run else None,
        }))

    @action(detail=False, methods=["post"])
    def scan(self, request):
        """立即扫描（同步执行，秒级完成；结果直接返回）。"""
        from apps.cscm.tasks.jobs import _scan_expiry

        changed = _scan_expiry()
        return Response(ok(changed))


def _level_of(c: Certificate, today):
    """兼容旧调用：统一走 services.expiry（docs 阈值）。"""
    from apps.cscm.services.expiry import expiry_level

    return expiry_level(c.not_after, today) or "NORMAL"


class MonitorServersView(viewsets.ViewSet):
    """服务器状态监控（原型 /monitoring/servers）：卡片墙 + 近 24 小时按小时的在线率（取 SERVER_CHECK 任务结果）。"""
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {"list": "resource:server:view", "check": "resource:server:check"}

    def list(self, request):
        from collections import defaultdict

        from apps.cscm.services.resource import server_payload
        from apps.cscm.views_resource import _related_counts

        servers = list(Server.objects.all().order_by("id"))
        counts = _related_counts(servers)
        since = timezone.now() - timezone.timedelta(hours=24)
        tasks = SslTask.objects.filter(task_type="SERVER_CHECK", create_time__gte=since).values_list("server_id", "task_status", "end_time")
        by_hour: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for _sid, st, t in tasks:
            if t:
                by_hour[timezone.localtime(t).strftime("%m-%d %H:00")]["total"] += 1
                by_hour[timezone.localtime(t).strftime("%m-%d %H:00")]["ok" if st == "SUCCESS" else "fail"] += 1
        hours = []
        for i in range(24, -1, -1):
            h = timezone.localtime(timezone.now() - timezone.timedelta(hours=i)).strftime("%m-%d %H:00")
            d = by_hour.get(h, {})
            total = d.get("total", 0)
            hours.append({"hour": h[6:], "hourFull": h,
                          "rate": round(100 * d.get("ok", 0) / total) if total else None, "ok": d.get("ok", 0), "total": total})
        online = sum(1 for s in servers if s.ssh_status == "ONLINE" and s.status == "ENABLED")
        last_full = Server.objects.aggregate(t=Max("last_check_time"))["t"]
        return Response(ok({"list": [server_payload(s, counts) for s in servers], "hours": hours,
                            "online": online, "total": len(servers),
                            "lastCheckTime": lt(last_full).strftime(DT) if last_full else None}))

    @action(detail=False, methods=["post"], url_path="check")
    def check(self, request):
        """立即全量检测（202 + 任务号）。"""
        ids = list(Server.objects.filter(status="ENABLED").values_list("id", flat=True))
        n = 0
        for sid in ids:
            try:
                submit("SERVER_CHECK", "服务器检测（全量）", params={"server_id": sid}, trigger="manual", user=request.user,
                       server_id=sid, dedupe_keys=(("server_id", sid),))
                n += 1
            except Exception:  # noqa: BLE001 单台去重冲突不影响其他
                continue
        return Response(ok({"count": n}, "TASK.ACCEPTED"), status=202)


class MonitorHttpsView(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {"list": "monitor:alert:view", "check": "monitor:alert:view"}

    def list(self, request):
        rows = []
        certs = list(Certificate.objects.filter(status="ACTIVE").exclude(deployed_version=""))
        servers = {x.id: x for x in Server.all_objects.filter(id__in=[c.server_id for c in certs])}
        for c in certs:
            latest = HealthCheck.objects.filter(certificate_id=c.id, check_type__in=("https", "cert_verify")).order_by("-id").first()
            rows.append({
                "id": c.id, "domain": c.primary_domain, "certId": c.id, "certificateName": c.certificate_name,
                "serverHost": servers[c.server_id].host if c.server_id in servers else "",
                "result": latest.result if latest else "—",
                "error": (latest.error_message or None) if latest else None,
                "httpStatus": latest.http_status if latest else None,
                "handshakeMs": latest.handshake_ms if latest else None,
                "fingerprintMatch": latest.fingerprint_match if latest else None,
                "servedFingerprint": latest.served_fingerprint if latest else "",
                "expectedFingerprint": c.fingerprint_sha256,
                "tlsOk": latest.tls_ok if latest else None,
                "chainValid": latest.chain_valid if latest else None,
                "checkTime": lt(latest.check_time).strftime(DT) if latest else None,
            })
        if q := request.query_params.get("search", "").strip():
            rows = [r for r in rows if q in r["domain"] or q in r["serverHost"]]
        counts = {"ALL": len(rows), "PASS": sum(1 for r in rows if r["result"] == "PASS"), "WARN": sum(1 for r in rows if r["result"] == "WARN"),
                  "FAIL": sum(1 for r in rows if r["result"] == "FAIL")}
        if tab := request.query_params.get("tab", "ALL"):
            if tab != "ALL":
                rows = [r for r in rows if r["result"] == tab]
        last = HealthCheck.objects.filter(check_type="https").aggregate(t=Max("check_time"))["t"]
        return Response(ok({"list": rows, "total": len(rows), "counts": counts, "lastCheckTime": lt(last).strftime(DT) if last else None,
                           "onlineRate": round(100 * counts["PASS"] / counts["ALL"]) if counts["ALL"] else None}))

    @action(detail=False, methods=["post"])
    def check(self, request):
        task = submit("HTTPS_CHECK", "HTTPS 健康检查（手动）", trigger="manual", user=request.user,
                      dedupe_keys=(("certificate_id", None),))
        return accepted(task)

    @action(detail=True, methods=["post"], url_path="check")
    def check_one(self, request, pk=None):
        """单域名重新检查（202 + 任务号）。"""
        c = Certificate.objects.filter(pk=pk).first()
        if not c:
            raise BizError(404, "SYS.NOT_FOUND", "证书不存在")
        task = submit("HTTPS_CHECK", f"HTTPS 检测 {c.primary_domain}", params={"certificateId": c.id},
                      trigger="manual", user=request.user, certificate_id=c.id, server_id=c.server_id,
                      dedupe_keys=(("certificate_id", c.id),))
        return accepted(task)


class MonitorAlertViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {
        "list": "monitor:alert:view", "ack": "monitor:alert:ack", "silence": "monitor:alert:silence",
        "ack_all": "monitor:alert:ack", "close": "monitor:alert:ack",
    }

    def list(self, request):
        base = Alert.all_objects.all()
        qs = base.order_by("-last_seen_at")
        qp = request.query_params
        tab = qp.get("tab", "OPEN")
        status_map = {"OPEN": "OPEN", "ACK": "ACKNOWLEDGED", "ACKNOWLEDGED": "ACKNOWLEDGED", "RESOLVED": "RESOLVED"}
        if status_map.get(tab):
            qs = qs.filter(status=status_map[tab])
        elif qp.get("status"):
            qs = qs.filter(status=qp["status"])
        if qp.get("level"):
            qs = qs.filter(level=qp["level"])
        if q := qp.get("search", "").strip():
            qs = qs.filter(Q(title__icontains=q) | Q(content__icontains=q) | Q(dedupe_key__icontains=q) | Q(object_type__icontains=q))
        page = _paginate(request, qs)
        from apps.cscm.models import NotificationChannel, NotificationLog

        items = page[0]
        logs = NotificationLog.objects.filter(alert_id__in=[a.id for a in items]).select_related(None)
        chan_ids = {l.channel_id for l in logs}
        chans = {c.id: c.channel_type for c in NotificationChannel.objects.filter(id__in=chan_ids)}
        chan_by_alert: dict[int, set[str]] = {}
        for l in logs:
            chan_by_alert.setdefault(l.alert_id, set()).add(chans.get(l.channel_id, "INAPP"))
        raw = {r["status"]: r["n"] for r in base.values("status").annotate(n=Count("id"))}
        counts = {"OPEN": raw.get("OPEN", 0), "ACK": raw.get("ACKNOWLEDGED", 0), "RESOLVED": raw.get("RESOLVED", 0), "ALL": sum(raw.values())}
        data = [{"id": a.id, "alertNo": a.alert_no, "type": a.alert_type, "level": a.level,
                 "title": a.title, "content": a.content,
                 "objectType": a.object_type, "objectId": a.object_id,
                 "target": f"{a.object_type}#{a.object_id}",
                 "status": "ACK" if a.status == "ACKNOWLEDGED" else a.status, "repeat": a.repeat_count,
                 "firstSeen": lt(a.first_seen_at).strftime(DT), "lastSeen": lt(a.last_seen_at).strftime(DT),
                 "channels": sorted(chan_by_alert.get(a.id, set())),
                 "ackedBy": a.acked_by or None, "resolvedAt": lt(a.resolved_at).strftime(DT) if a.resolved_at else None,
                 "silencedUntil": lt(a.silenced_until).strftime(DT) if a.silenced_until else None}
                for a in items]
        return Response(ok({"list": data, "total": page[1], "page": page[2], "page_size": page[3], "counts": counts}))

    @action(detail=False, methods=["post"], url_path="ack_all")
    def ack_all(self, request):
        """全部标为已读（顶栏铃铛「全部标为已读」）：OPEN → ACKNOWLEDGED，逐条留痕。"""
        now = timezone.now()
        by = getattr(request.user, "username", "")
        ids = list(Alert.all_objects.filter(status="OPEN").values_list("id", flat=True))
        Alert.all_objects.filter(id__in=ids).update(status="ACKNOWLEDGED", acked_by=by, acked_at=now, update_time=now)
        return Response(ok({"count": len(ids)}))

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

    @action(detail=True, methods=["post"], url_path="close")
    def close(self, request, pk=None):
        """关闭告警（docs/api.html alerts/{id}/close/：→ 关闭，{reason}；写审计）。与「恢复」同义，均落 RESOLVED。"""
        a = Alert.all_objects.filter(pk=pk).first()
        if not a:
            raise BizError(404, "SYS.NOT_FOUND", "告警不存在")
        reason = str((request.data or {}).get("reason") or "").strip()[:200]
        a.status, a.resolved_at = "RESOLVED", timezone.now()
        a.acked_by = a.acked_by or getattr(request.user, "username", "")
        a.content = (a.content or "") + (f"\n[人工关闭] {reason}" if reason else "\n[人工关闭]")
        a.save(update_fields=["status", "resolved_at", "acked_by", "content", "update_time"])
        return Response(ok({"id": a.id, "status": a.status}))

    @action(detail=True, methods=["post"])
    def silence(self, request, pk=None):
        minutes = int((request.data or {}).get("minutes") or 240)
        a = Alert.all_objects.filter(pk=pk).first()
        if not a:
            raise BizError(404, "SYS.NOT_FOUND", "告警不存在")
        a.silenced_until = timezone.now() + timezone.timedelta(minutes=minutes)
        a.save(update_fields=["silenced_until", "update_time"])
        return Response(ok({"id": a.id, "silencedUntil": lt(a.silenced_until).strftime(DT)}))


class DashboardView(viewsets.ViewSet):
    """仪表盘聚合（prototype views-dashboard.js）：一次请求返回 Hero / 指标卡 / 三张图 / 状态行所需数据。"""

    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {"list": "dashboard:overview:view"}

    def list(self, request):
        from datetime import timedelta

        from apps.cscm.views_logs import _op_action
        from apps.system.models import OperationLog

        servers = list(Server.objects.all().order_by("id"))
        certs = list(Certificate.objects.exclude(status="ARCHIVED"))
        today = timezone.localdate()
        by_level = {"NORMAL": 0, "REMIND": 0, "WARN": 0, "CRITICAL": 0, "EXPIRED": 0, "ERROR": 0, "PENDING": 0}
        expiring30 = 0
        from apps.cscm.services.expiry import expiry_level

        for c in certs:
            level = expiry_level(c.not_after, today) or c.expiry_level or "NORMAL"   # 实时计算，不依赖每日扫描
            if c.status == "PENDING":
                level = "PENDING"
            elif c.status == "ERROR":
                level = "ERROR"
            if level in by_level:
                by_level[level] += 1
            if level in ("REMIND", "WARN", "CRITICAL"):
                expiring30 += 1
        failed_qs = SslTask.objects.filter(task_status="FAILED").order_by("-id")
        open_alerts = Alert.all_objects.filter(status="OPEN").count()
        # 近 14 天任务柱状（成功 / 失败）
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
            trend.append({"week": f"{start.month}/{start.day}", "count": n, "hot": w < 2})
        cert_names = {c.id: (c.certificate_name, c.acme_environment) for c in certs}
        server_names = {x.id: x.server_name for x in servers}

        def task_row(t):
            return {"id": t.id, "taskNo": t.task_no, "taskType": t.task_type, "taskName": t.task_name, "taskStatus": t.task_status,
                    "certificateId": t.certificate_id, "certificateName": cert_names.get(t.certificate_id, (None, None))[0],
                    "environment": cert_names.get(t.certificate_id, (None, None))[1],
                    "triggerType": t.trigger_type, "triggeredBy": t.triggered_by_name or "系统",
                    "createTime": lt(t.create_time).strftime(DT), "endTime": lt(t.end_time).strftime(DT) if t.end_time else None,
                    "errorMessage": t.error_message or ""}

        op_logs = []
        for o in OperationLog.objects.order_by("-id")[:8]:
            module_name, action, obj_id = _op_action(o.method, o.path)
            params = (o.params or "").strip()
            op_logs.append({"id": o.id, "user": o.username or "系统", "moduleName": module_name, "action": action,
                            "object": f"#{obj_id}" if obj_id else (params[:60] if params and params != "{}" else "—"),
                            "time": lt(o.create_time).strftime(DT)})

        last_scan = SslTask.objects.filter(task_type__in=("CERT_RENEW", "SERVER_CHECK"), trigger_type="scheduled").order_by("-id").first()
        last_any_scan = SslTask.objects.filter(task_type__in=("CERT_RENEW",)).order_by("-id").first()
        return Response(ok({
            "date": today.strftime("%Y-%m-%d"),
            "servers": {"total": len(servers),
                        "online": sum(1 for x in servers if x.ssh_status == "ONLINE"),
                        "list": [{"id": x.id, "serverName": x.server_name, "host": x.host, "sshPort": x.ssh_port, "osType": x.os_type,
                                  "sshStatus": x.ssh_status, "nginxStatus": x.nginx_status, "nginxVersion": x.nginx_version,
                                  "sshLatencyMs": x.ssh_latency_ms, "diskUsedGb": x.disk_used_gb, "diskTotalGb": x.disk_total_gb,
                                  "lastCheckTime": lt(x.last_check_time).strftime("%H:%M") if x.last_check_time else None} for x in servers[:8]],
                        "lastCheckTime": lt(max((x.last_check_time for x in servers if x.last_check_time), default=None)).strftime(DT) if any(x.last_check_time for x in servers) else None},
            "domains": Domain.objects.count(),
            "providers": DnsProvider.objects.count(),
            "certs": {"total": len(certs), "levels": by_level, "expiring30": expiring30,
                      "autoRenew": sum(1 for c in certs if c.auto_renew)},
            "failedTasks": failed_qs.count(), "failedTaskList": [task_row(t) for t in failed_qs[:8]],
            "openAlerts": open_alerts,
            "issueTasks": [task_row(t) for t in SslTask.objects.filter(task_type="CERT_ISSUE").order_by("-id")[:5]],
            "recentDeployments": [{"id": d.id, "deployNo": d.deploy_no, "deployStatus": d.deploy_status, "version": d.release_version,
                                   "certName": cert_names.get(d.certificate_id, ("—",))[0], "serverName": server_names.get(d.server_id, "—"),
                                   "deployTime": lt(d.deploy_time).strftime(DT) if d.deploy_time else lt(d.create_time).strftime(DT),
                                   "rollbackTime": lt(d.rollback_time).strftime(DT) if d.rollback_time else None}
                                  for d in Deployment.all_objects.order_by("-id")[:6]],
            "opLogs": op_logs,
            "lastRenewCheck": lt((last_any_scan.end_time or last_any_scan.create_time)).strftime(DT) if last_any_scan else None,
            "lastScheduleCheck": lt((last_scan.end_time or last_scan.create_time)).strftime(DT) if last_scan else None,
            "taskBars": bars, "trend": trend,
        }))


def _paginate(request, qs):
    from rest_framework.pagination import PageNumberPagination

    p = PageNumberPagination()
    p.page_size_query_param = "page_size"
    items = p.paginate_queryset(qs, request)
    return items, p.page.paginator.count, p.page.number, p.get_page_size(request)
