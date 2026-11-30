"""证书接口（docs/api.html 证书）：申请（202）/ 预检 / 列表 / 详情 / 续期 / 归档。"""
from collections import Counter

from django.db.models import Count, Q
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.common.exceptions import ParamInvalid
from apps.common.permissions import RbacPermission
from apps.common.response import ok, lt
from apps.cscm.models import Certificate, CertificateDomain, Deployment, Domain, HealthCheck, Server, SslTask
from apps.cscm.services.issue import precheck
from apps.cscm.tasks.framework import submit, task_payload
from apps.cscm.views_deploy import deployment_payload


SIG_ALGO = {"ecdsa": "ECDSA with SHA-256", "rsa": "RSA with SHA-256", "ed25519": "Ed25519"}


def cert_payload(c: Certificate, detail: bool = False, server=None, san_count: int | None = None) -> dict:
    """证书（列表批量传入 server / san_count 避免逐行查询；detail 返回剩余天数等）。"""
    san_ids = list(CertificateDomain.objects.filter(certificate_id=c.id).values_list("domain_id", flat=True))
    names = list(Domain.objects.filter(id__in=san_ids).values_list("domain_name", flat=True))
    server = server or (Server.all_objects.filter(id=c.server_id).first() if c.server_id else None)
    remaining = None
    if c.not_after:
        remaining = (c.not_after.date() - timezone.localdate()).days
    if c.expiry_level in ("", None) and c.status == "ACTIVE":
        c.expiry_level = ("EXPIRED" if remaining is not None and remaining < 0 else
                          "CRITICAL" if remaining is not None and remaining <= 7 else
                          "WARN" if remaining is not None and remaining <= 15 else
                          "REMIND" if remaining is not None and remaining <= 30 else "NORMAL")
    data = {
        "id": c.id, "certificateName": c.certificate_name, "lineageName": c.lineage_name,
        "primaryDomain": c.primary_domain, "domains": names or [c.primary_domain],
        "sanCount": (max(len(names) - 1, 0) if san_count is None else san_count),
        "serverId": c.server_id, "serverName": server.server_name if server else "—",
        "serverHost": f"{server.host}:{server.ssh_port}" if server else "—",
        "serverSsh": server.ssh_status if server else "UNKNOWN", "serverNginx": server.nginx_status if server else "UNKNOWN",
        "acmeEnvironment": c.acme_environment,
        "issuer": c.issuer or ("Let's Encrypt" if c.status == "ACTIVE" else ""),
        "serialNumber": c.serial_number,
        "fingerprint": c.fingerprint_sha256,
        "fingerprintMasked": (c.fingerprint_sha256[:8] + "…" + c.fingerprint_sha256[-4:]) if c.fingerprint_sha256 else None,
        "keyType": c.key_type,
        "signatureAlgorithm": next((v for k, v in SIG_ALGO.items() if k in (c.key_type or "").lower()), c.key_type or "—"),
        "notBefore": lt(c.not_before).strftime("%Y-%m-%d") if c.not_before else None,
        "notAfter": lt(c.not_after).strftime("%Y-%m-%d") if c.not_after else None,
        "status": c.status, "expiryLevel": c.expiry_level or "PENDING",
        "autoRenew": c.auto_renew, "autoDeploy": c.auto_deploy,
        "healthCheckMode": c.health_check_mode,
        "acmeEmail": c.acme_email or None,
        "deployPath": c.deploy_path or (f"{server.ssl_base_path}/{c.primary_domain}" if server else ""),
        "lastRenewTime": lt(c.last_renew_time).strftime("%Y-%m-%d %H:%M") if c.last_renew_time else None,
        "lastDeployTime": lt(c.last_deploy_time).strftime("%Y-%m-%d") if c.last_deploy_time else None,
        "lastVerifyTime": lt(c.last_verify_time).strftime("%Y-%m-%d %H:%M") if c.last_verify_time else None,
        "deployedVersion": c.deployed_version or None,
        "error": c.error_message or None,
        "createTime": lt(c.create_time).strftime("%Y-%m-%d %H:%M"),
    }
    if detail:
        data["remainingDays"] = remaining
    return data


class CertificateViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {
        "list": "cert:certificate:view", "retrieve": "cert:certificate:view",
        "precheck": "cert:certificate:issue", "apply": "cert:certificate:issue",
        "update": "cert:certificate:update", "archive": "cert:certificate:archive",
        "renew": "cert:certificate:renew", "check": "cert:certificate:check",
        "deploy": "cert:certificate:deploy", "related": "cert:certificate:view", "https_check": "cert:certificate:check",
    }

    def list(self, request):
        """证书列表（原型 /certificates）：标签 全部 / 正常 / 即将到期 / 已过期 / 异常 / 申请中；服务器 / 环境筛选。"""
        from django.db.models import Q

        from apps.cscm.views_common import tab_counts

        base = Certificate.objects.all()
        qs = base.order_by("-id")
        qp = request.query_params
        today = timezone.localdate()
        # 到期级别：优先用回写字段；为空时按到期天数计算（扫描任务未跑过的新证书）
        tab = qp.get("tab", "ALL")
        lvl = {"NORMAL": ["NORMAL"], "EXPIRED": ["EXPIRED"], "ERROR": ["ERROR"], "PENDING": ["PENDING"],
               "EXPIRING": ["REMIND", "WARN", "CRITICAL"]}.get(tab)
        if lvl:
            qs = qs.filter(expiry_level__in=lvl)
        if qp.get("server_id"):
            qs = qs.filter(server_id=qp["server_id"])
        if qp.get("environment"):
            qs = qs.filter(acme_environment=qp["environment"])
        if q := qp.get("search", "").strip():
            dom_ids = list(Domain.objects.filter(domain_name__icontains=q).values_list("id", flat=True))
            cert_ids = list(CertificateDomain.objects.filter(domain_id__in=dom_ids).values_list("certificate_id", flat=True))
            qs = qs.filter(Q(certificate_name__icontains=q) | Q(primary_domain__icontains=q) | Q(lineage_name__icontains=q)
                           | Q(serial_number__icontains=q) | Q(id__in=cert_ids))
        page = _paginate(request, qs)
        items = page[0]
        servers = {x.id: x for x in Server.all_objects.filter(id__in=[c.server_id for c in items])}
        san_n = Counter(CertificateDomain.objects.filter(certificate_id__in=[c.id for c in items]).values_list("certificate_id", flat=True))
        # 级别为空的行按日期归类后再计数
        raw = {r["expiry_level"] or "": r["n"] for r in base.values("expiry_level").annotate(n=Count("id"))}
        undated = list(base.filter(expiry_level="").values_list("not_after", "status"))
        for na, st in undated:
            if st == "PENDING":
                raw["PENDING"] = raw.get("PENDING", 0) + 1
            elif na is None:
                raw["ERROR"] = raw.get("ERROR", 0) + 1
            else:
                d = (na.date() - today).days
                k = "EXPIRED" if d < 0 else "CRITICAL" if d <= 7 else "WARN" if d <= 15 else "REMIND" if d <= 30 else "NORMAL"
                raw[k] = raw.get(k, 0) + 1
        counts = {"ALL": sum(raw.values()), "NORMAL": raw.get("NORMAL", 0), "EXPIRING": raw.get("REMIND", 0) + raw.get("WARN", 0) + raw.get("CRITICAL", 0),
                  "EXPIRED": raw.get("EXPIRED", 0), "ERROR": raw.get("ERROR", 0), "PENDING": raw.get("PENDING", 0)}
        return Response(ok({"list": [cert_payload(c, server=servers.get(c.server_id), san_count=max(san_n[c.id] - 1, 0)) for c in items],
                            "total": page[1], "page": page[2], "page_size": page[3], "counts": counts}))

    def retrieve(self, request, pk=None):
        c = Certificate.objects.filter(pk=pk).first()
        if not c:
            raise _err(404, "SYS.NOT_FOUND", "证书不存在")
        server = Server.all_objects.filter(id=c.server_id).first()
        return Response(ok(cert_payload(c, detail=True, server=server)))

    @action(detail=True, methods=["get"], url_path="related")
    def related(self, request, pk=None):
        """证书详情标签页数据（原型 /certificates/:id）：申请与续期历史 / 部署历史 / 检测结果 / 操作日志。"""

        from apps.system.models import OperationLog

        c = Certificate.objects.filter(pk=pk).first()
        if not c:
            raise _err(404, "SYS.NOT_FOUND", "证书不存在")
        history = [task_payload(t) for t in SslTask.objects.filter(certificate_id=c.id, task_type__in=("CERT_ISSUE", "CERT_RENEW")).order_by("-id")[:100]]
        deps = list(Deployment.all_objects.filter(certificate_id=c.id).order_by("-id")[:100])
        checks = [{"id": h.id, "checkTime": lt(h.check_time).strftime("%Y-%m-%d %H:%M:%S"), "checkType": h.check_type, "httpStatus": h.http_status,
                   "handshakeMs": h.handshake_ms, "fingerprintMatch": h.fingerprint_match, "result": h.result, "error": h.error_message or None}
                  for h in HealthCheck.objects.filter(certificate_id=c.id).order_by("-check_time")[:100]]
        logs = [{"id": o.id, "opTime": lt(o.create_time).strftime("%Y-%m-%d %H:%M:%S"), "userName": o.username or "系统",
                 "module": o.module or "", "action": f"{o.method} {o.path}", "result": "SUCCESS" if o.code == 200 else "FAILED",
                 "detail": (o.params or "")[:200]}
                for o in OperationLog.objects.filter(Q(path__icontains=f"/certificates/{c.id}/") | Q(params__icontains=c.primary_domain)
                                                      | Q(params__icontains=c.certificate_name)).order_by("-id")[:100]]
        return Response(ok({"history": history, "deployments": [deployment_payload(d) for d in deps], "checks": checks, "logs": logs}))

    @action(detail=True, methods=["post"])
    def check(self, request, pk=None):
        """证书有效性检测（202 + 任务号）。"""
        c = Certificate.objects.filter(pk=pk).first()
        if not c:
            raise _err(404, "SYS.NOT_FOUND", "证书不存在")
        task = submit("CERT_VERIFY", f"证书检测 {c.primary_domain}", params={"certificateId": c.id},
                      trigger="manual", user=request.user, certificate_id=c.id, server_id=c.server_id,
                      dedupe_keys=(("certificate_id", c.id),))
        return Response(ok({"taskId": task.id, "taskNo": task.task_no}, "TASK.ACCEPTED"), status=202)

    @action(detail=True, methods=["post"], url_path="https_check")
    def https_check(self, request, pk=None):
        """HTTPS 连通性检测（202 + 任务号）。"""
        c = Certificate.objects.filter(pk=pk).first()
        if not c:
            raise _err(404, "SYS.NOT_FOUND", "证书不存在")
        task = submit("HTTPS_CHECK", f"HTTPS 检测 {c.primary_domain}", params={"certificateId": c.id, "domain": c.primary_domain},
                      trigger="manual", user=request.user, certificate_id=c.id, server_id=c.server_id,
                      dedupe_keys=(("certificate_id", c.id),))
        return Response(ok({"taskId": task.id, "taskNo": task.task_no}, "TASK.ACCEPTED"), status=202)

    @action(detail=False, methods=["post"])
    def precheck(self, request):
        body = request.data or {}
        return Response(ok(precheck(
            domain_names=body.get("domains") or [],
            server_id=body.get("serverId"), dns_provider_id=body.get("dnsProviderId"),
            environment=body.get("environment") or "staging")))

    @action(detail=False, methods=["post"])
    def apply(self, request):
        """申请证书（202 + 任务号，docs/api.html 异步接口；开发默认 Staging）。"""
        body = request.data or {}
        names = [n.strip().lower() for n in (body.get("domains") or []) if n.strip()]
        if not names:
            raise ParamInvalid(message="至少填写一个域名",
                               errors=[{"field": "domains", "msgCode": "SYS.REQUIRED"}])
        if not body.get("serverId") or not body.get("dnsProviderId"):
            raise ParamInvalid(message="必须选择目标服务器与 DNS 服务商", errors=[
                {"field": "serverId", "msgCode": "SYS.REQUIRED"},
                {"field": "dnsProviderId", "msgCode": "SYS.REQUIRED"}])
        environment = body.get("environment") or "staging"
        if environment == "production":
            # docs：不做纯静态授权页；生产签发必须显式确认 + 操作留痕（记录在任务 params）
            if not body.get("confirmProduction"):
                raise ParamInvalid(message="Production 签发需显式确认并经授权",
                                   errors=[{"field": "confirmProduction", "msgCode": "CERT.PROD_CONFIRM_REQUIRED"}])
        task = submit(
            "CERT_ISSUE", f"申请证书 {names[0]}" + (" 等" if len(names) > 1 else ""),
            params={"domains": names, "serverId": body["serverId"],
                    "dnsProviderId": body["dnsProviderId"], "environment": environment,
                    "certificateName": (body.get("certificateName") or "").strip(),
                    "acmeEmail": (body.get("acmeEmail") or "").strip(),
                    "autoRenew": body.get("autoRenew", True) is not False, "autoDeploy": body.get("autoDeploy", True) is not False,
                    "confirmProduction": bool(body.get("confirmProduction"))},
            trigger="manual", user=request.user, server_id=body["serverId"],
            dedupe_keys=(("certificate_id", None),))
        return Response(ok({"taskId": task.id, "taskNo": task.task_no,
                            "taskType": task.task_type}, "TASK.ACCEPTED"), status=202)

    def update(self, request, pk=None):
        c = Certificate.objects.filter(pk=pk).first()
        if not c:
            raise _err(404, "SYS.NOT_FOUND", "证书不存在")
        body = request.data or {}
        for f in ("autoRenew", "autoDeploy"):
            if f in body:
                setattr(c, f, bool(body[f]))
        if "healthCheckMode" in body:
            c.health_check_mode = body["healthCheckMode"]
        c.save(update_fields=["auto_renew", "auto_deploy", "health_check_mode", "update_time"])
        return Response(ok(cert_payload(c)))

    @action(detail=True, methods=["post"])
    def deploy(self, request, pk=None):
        """手动部署（202 + 任务号；docs：部署确认由前端二次确认完成）。"""
        c = Certificate.objects.filter(pk=pk).first()
        if not c:
            raise _err(404, "SYS.NOT_FOUND", "证书不存在")
        if c.status != "ACTIVE":
            raise _err(400, "CERT.NOT_ACTIVE", "仅有效证书可部署")
        from apps.cscm.services.deploy import _combined_checksum
        from apps.cscm.services.certbot import lineage_dir
        if not (lineage_dir(c.lineage_name) / "fullchain.pem").exists():
            raise _err(400, "CERT.LINEAGE_MISSING", "lineage 文件缺失（中央服务器 Certbot 目录）")
        _combined_checksum(c.lineage_name)   # 顺带验证私钥可读
        task = submit("CERT_DEPLOY", f"部署证书 {c.certificate_name}",
                      params={"certificateId": c.id}, trigger="manual", user=request.user,
                      certificate_id=c.id, server_id=c.server_id,
                      dedupe_keys=(("certificate_id", c.id),))
        return Response(ok({"taskId": task.id, "taskNo": task.task_no}, "TASK.ACCEPTED"), status=202)

    @action(detail=True, methods=["post"])
    def archive(self, request, pk=None):
        """归档（删除实为归档，docs/modules.html）：停止续期与部署、释放域名。"""
        c = Certificate.objects.filter(pk=pk).first()
        if not c:
            raise _err(404, "SYS.NOT_FOUND", "证书不存在")
        c.status = "ARCHIVED"
        c.save(update_fields=["status", "update_time"])
        CertificateDomain.objects.filter(certificate_id=c.id).delete()   # 释放域名占用
        return Response(ok(None, "CERT.ARCHIVED"))

    @action(detail=True, methods=["post"])
    def renew(self, request, pk=None):
        c = Certificate.objects.filter(pk=pk).first()
        if not c:
            raise _err(404, "SYS.NOT_FOUND", "证书不存在")
        force = bool((request.data or {}).get("force"))
        task = submit("CERT_RENEW", f"续期证书 {c.certificate_name}",
                      params={"certificateId": c.id, "force": force}, trigger="manual",
                      user=request.user, certificate_id=c.id,
                      dedupe_keys=(("certificate_id", c.id),))
        return Response(ok({"taskId": task.id, "taskNo": task.task_no}, "TASK.ACCEPTED"), status=202)


class TaskOpsMixin:  # 任务重试 / 取消入口已由 views_task.TaskViewSet 提供
    pass


def _paginate(request, qs):
    from rest_framework.pagination import PageNumberPagination

    p = PageNumberPagination()
    p.page_size_query_param = "page_size"
    items = p.paginate_queryset(qs, request)
    return items, p.page.paginator.count, p.page.number, p.get_page_size(request)


def _err(*args):
    from apps.common.exceptions import BizError

    return BizError(args[0], args[1], args[2] if len(args) > 2 else "")
