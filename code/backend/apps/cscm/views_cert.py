"""证书接口（docs/api.html 证书）：申请（202）/ 预检 / 列表 / 详情 / 续期 / 归档。"""
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.common.exceptions import ParamInvalid
from apps.common.permissions import RbacPermission
from apps.common.response import ok
from apps.cscm.models import Certificate, CertificateDomain, Domain, SslTask
from apps.cscm.services.issue import precheck
from apps.cscm.tasks.framework import submit, task_payload


def cert_payload(c: Certificate, detail: bool = False) -> dict:
    san_ids = list(CertificateDomain.objects.filter(certificate_id=c.id)
                   .values_list("domain_id", flat=True))
    names = list(Domain.objects.filter(id__in=san_ids).values_list("domain_name", flat=True))
    data = {
        "id": c.id, "certificateName": c.certificate_name, "lineageName": c.lineage_name,
        "primaryDomain": c.primary_domain, "domains": names or [c.primary_domain],
        "serverId": c.server_id, "acmeEnvironment": c.acme_environment,
        "issuer": c.issuer, "serialNumber": c.serial_number,
        "fingerprint": c.fingerprint_sha256,
        "fingerprintMasked": (c.fingerprint_sha256[:8] + "…" + c.fingerprint_sha256[-4:]) if c.fingerprint_sha256 else None,
        "keyType": c.key_type,
        "notBefore": c.not_before.strftime("%Y-%m-%d") if c.not_before else None,
        "notAfter": c.not_after.strftime("%Y-%m-%d") if c.not_after else None,
        "status": c.status, "expiryLevel": c.expiry_level,
        "autoRenew": c.auto_renew, "autoDeploy": c.auto_deploy,
        "healthCheckMode": c.health_check_mode,
        "lastRenewTime": c.last_renew_time.strftime("%Y-%m-%d %H:%M") if c.last_renew_time else None,
        "lastDeployTime": c.last_deploy_time.strftime("%Y-%m-%d %H:%M") if c.last_deploy_time else None,
        "deployedVersion": c.deployed_version or None,
        "error": c.error_message or None,
        "createTime": c.create_time.strftime("%Y-%m-%d %H:%M"),
    }
    if detail:
        remaining = None
        if c.not_after:
            remaining = (c.not_after.date() - c.create_time.date()).days
        data["remainingDays"] = remaining
    return data


class CertificateViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {
        "list": "cert:certificate:view", "retrieve": "cert:certificate:view",
        "precheck": "cert:certificate:issue", "apply": "cert:certificate:issue",
        "update": "cert:certificate:update", "archive": "cert:certificate:archive",
        "renew": "cert:certificate:renew", "check": "cert:certificate:check",
        "deploy": "cert:certificate:deploy",
    }

    def list(self, request):
        qs = Certificate.objects.all().order_by("-id")
        qp = request.query_params
        if qp.get("status"):
            qs = qs.filter(status=qp["status"])
        elif qp.get("tab") == "ACTIVE":
            qs = qs.filter(status="ACTIVE")
        elif qp.get("tab") == "EXPIRED":
            qs = qs.filter(status="EXPIRED")
        elif qp.get("tab") == "PENDING":
            qs = qs.filter(status="PENDING")
        if q := qp.get("search", "").strip():
            from django.db.models import Q

            qs = qs.filter(Q(certificate_name__icontains=q) | Q(primary_domain__icontains=q)
                           | Q(lineage_name__icontains=q))
        page = _paginate(request, qs)
        return Response(ok({"list": [cert_payload(c) for c in page[0]],
                            "total": page[1], "page": page[2], "page_size": page[3]}))

    def retrieve(self, request, pk=None):
        c = Certificate.objects.filter(pk=pk).first()
        if not c:
            raise _err(404, "SYS.NOT_FOUND", "证书不存在")
        return Response(ok(cert_payload(c, detail=True)))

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
