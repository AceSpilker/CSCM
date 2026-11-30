"""部署记录接口（docs/api.html 部署记录）：部署（202）/ 列表 / 详情 / 回滚（202）。"""
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.common.exceptions import BizError, ParamInvalid
from apps.common.permissions import RbacPermission
from apps.common.response import ok, lt
from apps.cscm.errors import STATUS_INVALID, err
from apps.cscm.models import Certificate, Deployment, DeploymentStep, Server, SslTask
from apps.cscm.tasks.framework import accepted, submit
from apps.cscm.views_common import csv_response, require_confirm, tab_counts

TRIGGER_LABEL = {"manual": "手动", "scheduled": "定时", "hook": "Hook", "system": "系统", "retry": "重试", "compensate": "补偿"}


def deployment_payload(d: Deployment, with_steps: bool = False, cert=None, server=None, task=None,
                        san_count: int = 0) -> dict:
    """列表批量传入 cert / server / task 避免逐行查询；详情页按需单查。"""
    if cert is None and d.certificate_id:
        cert = Certificate.all_objects.filter(id=d.certificate_id).first()
    if server is None and d.server_id:
        server = Server.all_objects.filter(id=d.server_id).first()
    if task is None and d.task_id:
        task = SslTask.all_objects.filter(id=d.task_id).first()
    data = {
        "id": d.id, "deployNo": d.deploy_no,
        "certId": d.certificate_id, "certName": cert.certificate_name if cert else "—",
        "primaryDomain": cert.primary_domain if cert else "—",
        "sanCount": san_count,
        "serverId": d.server_id, "serverName": server.server_name if server else "—",
        "serverHost": f"{server.host}:{server.ssh_port}" if server else "—",
        "taskId": d.task_id, "taskNo": task.task_no if task else None,
        "triggerType": task.trigger_type if task else None,
        "triggeredBy": (task.triggered_by_name if task and task.triggered_by_name else None) or "系统",
        "version": d.release_version, "prevVersion": d.prev_version or None,
        "checksum": d.checksum_sha256.split(":")[0],
        "deployStatus": d.deploy_status,
        "nginxCheck": d.nginx_check_status or "—", "healthCheck": d.health_check_status or "—",
        "currentStep": d.current_step or None, "error": d.error_message or None,
        "deployTime": lt(d.deploy_time).strftime("%Y-%m-%d %H:%M") if d.deploy_time else None,
        "rollbackTime": lt(d.rollback_time).strftime("%Y-%m-%d %H:%M:%S") if d.rollback_time else None,
        "createTime": lt(d.create_time).strftime("%Y-%m-%d %H:%M:%S"),
    }
    # 操作可用性由后端判定（docs/modules.html 部署记录）：回滚仅 SUCCESS 且非当前版本；重新部署仅 FAILED / ROLLED_BACK
    is_current = bool(cert and cert.deployed_version and cert.deployed_version == d.release_version)
    data["canRollback"] = d.deploy_status == "SUCCESS" and not is_current and bool(cert) and cert.status == "ACTIVE"
    data["canRedeploy"] = d.deploy_status in ("FAILED", "ROLLED_BACK") and bool(cert) and cert.status == "ACTIVE"
    if with_steps:
        steps = DeploymentStep.objects.filter(deployment_id=d.id).order_by("step_no")
        data["steps"] = [{
            "stepNo": s.step_no, "code": s.step_code, "status": s.step_status,
            "output": s.output, "durationMs": s.duration_ms,
            "startedAt": lt(s.started_at).strftime("%H:%M:%S") if s.started_at else None,
        } for s in steps]
    return data


class DeploymentViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {
        "list": "cert:deployment:view", "retrieve": "cert:deployment:view",
        "rollback": "cert:deployment:rollback", "export": "cert:deployment:view",
        "redeploy": "cert:certificate:deploy", "verify": "cert:certificate:check",
    }

    def _filtered(self, request):
        """列表与导出共用的筛选：标签 / 服务器 / 关键字（编号、证书、域名、服务器、版本）。"""
        from django.db.models import Q

        base = Deployment.all_objects.all()
        qs = base.order_by("-id")
        qp = request.query_params
        tab = qp.get("tab", "ALL")
        if tab in ("SUCCESS", "ROLLED_BACK", "FAILED", "RUNNING", "PENDING"):
            qs = qs.filter(deploy_status=tab)
        if qp.get("server_id"):
            qs = qs.filter(server_id=qp["server_id"])
        if q := qp.get("search", "").strip():
            cert_ids = list(Certificate.all_objects.filter(
                Q(certificate_name__icontains=q) | Q(primary_domain__icontains=q)).values_list("id", flat=True))
            server_ids = list(Server.all_objects.filter(
                Q(server_name__icontains=q) | Q(host__icontains=q)).values_list("id", flat=True))
            qs = qs.filter(Q(deploy_no__icontains=q) | Q(release_version__icontains=q)
                           | Q(certificate_id__in=cert_ids) | Q(server_id__in=server_ids))
        return base, qs

    def list(self, request):
        from apps.cscm.views_task import _page

        base, qs = self._filtered(request)
        counts = tab_counts(base, "deploy_status", ["SUCCESS", "ROLLED_BACK", "FAILED"])
        items, total, page_no, page_size = _page(request, qs)
        certs = {c.id: c for c in Certificate.all_objects.filter(
            id__in=[d.certificate_id for d in items])}
        servers = {s.id: s for s in Server.all_objects.filter(id__in=[d.server_id for d in items])}
        tasks = {t.id: t for t in SslTask.all_objects.filter(id__in=[d.task_id for d in items if d.task_id])}
        from collections import Counter
        from apps.cscm.models import CertificateDomain
        san_n = Counter(CertificateDomain.objects.filter(certificate_id__in=list(certs)).values_list("certificate_id", flat=True))
        return Response(ok({"list": [deployment_payload(d, cert=certs.get(d.certificate_id), server=servers.get(d.server_id),
                                                   task=tasks.get(d.task_id), san_count=max(san_n[d.certificate_id] - 1, 0))
                                    for d in items],
                            "total": total, "page": page_no, "page_size": page_size, "counts": counts}))

    @action(detail=False, methods=["get"], url_path="export")
    def export(self, request):
        """导出记录（CSV，按当前筛选；docs/modules.html 日志导出为异步任务，此处记录量小采用同步导出）。"""
        _, qs = self._filtered(request)
        certs = {c.id: c for c in Certificate.all_objects.filter(
            id__in=list(qs.values_list("certificate_id", flat=True)[:2000]))}
        servers = {s.id: s for s in Server.all_objects.filter(
            id__in=list(qs.values_list("server_id", flat=True)[:2000]))}
        rows = (deployment_payload(d, cert=certs.get(d.certificate_id), server=servers.get(d.server_id)) for d in qs[:10001])
        return csv_response("cscm-deployments",
                            ["部署编号", "证书", "主域名", "目标服务器", "服务器地址", "版本", "上一版本", "状态",
                             "Nginx 检查", "健康检查", "部署时间", "回滚时间", "SHA-256"],
                            ([r["deployNo"], r["certName"], r["primaryDomain"], r["serverName"], r["serverHost"], r["version"],
                              r["prevVersion"], r["deployStatus"], r["nginxCheck"], r["healthCheck"], r["deployTime"],
                              r["rollbackTime"], r["checksum"]] for r in rows))

    def retrieve(self, request, pk=None):
        d = Deployment.all_objects.filter(pk=pk).first()
        if not d:
            raise BizError(404, "SYS.NOT_FOUND", "部署记录不存在")
        task = SslTask.all_objects.filter(id=d.task_id).first()
        logs = []
        if task:
            from apps.cscm.models import TaskLog

            logs = [{"seq": l.seq, "level": l.level, "message": l.message} for l in
                    TaskLog.objects.filter(task_id=task.id).order_by("seq")[:500]]
        data = deployment_payload(d, with_steps=True)
        data["logs"] = logs
        return Response(ok(data))

    @action(detail=True, methods=["post"])
    def rollback(self, request, pk=None):
        """回滚到此版本（docs/api.html rollback/：{confirm:true, reason?}）。
        仅对 SUCCESS 且不是该服务器当前版本的记录可用（否则 3014）；新建 CERT_ROLLBACK 任务与部署记录。"""
        body = request.data or {}
        d = Deployment.all_objects.filter(pk=pk).first()
        if not d:
            raise BizError(404, "SYS.NOT_FOUND", "部署记录不存在")
        cert = Certificate.all_objects.filter(id=d.certificate_id).first()
        if d.deploy_status != "SUCCESS":
            raise err(*STATUS_INVALID, message="仅部署成功的记录可回滚")
        if not cert or cert.status != "ACTIVE":
            raise err(*STATUS_INVALID, message="证书已归档或不存在，不能回滚")
        if cert.deployed_version and cert.deployed_version == d.release_version:
            raise err(*STATUS_INVALID, message="该版本已是服务器上的当前版本")
        require_confirm(body)
        task = submit("CERT_ROLLBACK", f"回滚 {d.deploy_no} → {d.release_version}",
                      params={"deploymentId": d.id, "targetVersion": d.release_version,
                              "reason": str(body.get("reason") or "")[:200]},
                      trigger="manual", user=request.user,
                      deployment_id=d.id, certificate_id=d.certificate_id, server_id=d.server_id,
                      dedupe_keys=(("certificate_id", d.certificate_id),))
        return accepted(task)

    @action(detail=True, methods=["post"])
    def redeploy(self, request, pk=None):
        """重新部署（docs/modules.html：仅 FAILED / ROLLED_BACK 的记录可用，以证书当前版本重新执行）。"""
        body = request.data or {}
        d = Deployment.all_objects.filter(pk=pk).first()
        if not d:
            raise BizError(404, "SYS.NOT_FOUND", "部署记录不存在")
        if d.deploy_status not in ("FAILED", "ROLLED_BACK"):
            raise err(*STATUS_INVALID, message="仅失败或已回滚的记录可重新部署")
        from apps.cscm.services.cert_ops import deploy_certificate

        cert = Certificate.all_objects.filter(id=d.certificate_id).first()
        return accepted(deploy_certificate(cert, body, request.user))

    @action(detail=True, methods=["post"])
    def verify(self, request, pk=None):
        """同步：对目标服务器做一次 HTTPS 健康检查并返回结果（docs/api.html deployments/{id}/verify/）。"""
        from apps.cscm.services.deploy import health_check

        d = Deployment.all_objects.filter(pk=pk).first()
        if not d:
            raise BizError(404, "SYS.NOT_FOUND", "部署记录不存在")
        cert = Certificate.all_objects.filter(id=d.certificate_id).first()
        server = Server.all_objects.filter(id=d.server_id).first()
        if not cert or not server:
            raise BizError(404, "SYS.NOT_FOUND", "证书或服务器已不存在")
        # 耗时操作（TLS 握手）按规范应在任务中执行：此处只登记一次 HTTPS_CHECK 任务，结果写 ssl_health_check
        task = submit("HTTPS_CHECK", f"HTTPS 检测 {cert.primary_domain}", params={"certificateId": cert.id, "domain": cert.primary_domain},
                      trigger="manual", user=request.user, certificate_id=cert.id, server_id=server.id,
                      dedupe_keys=(("certificate_id", cert.id),))
        return accepted(task)
