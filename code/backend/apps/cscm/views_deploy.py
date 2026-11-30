"""部署记录接口（docs/api.html 部署记录）：部署（202）/ 列表 / 详情 / 回滚（202）。"""
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.common.exceptions import BizError, ParamInvalid
from apps.common.permissions import RbacPermission
from apps.common.response import ok
from apps.cscm.models import Certificate, Deployment, DeploymentStep, Server, SslTask
from apps.cscm.tasks.framework import submit


def deployment_payload(d: Deployment, with_steps: bool = False) -> dict:
    cert = Certificate.all_objects.filter(id=d.certificate_id).first()
    server = Server.all_objects.filter(id=d.server_id).first()
    data = {
        "id": d.id, "deployNo": d.deploy_no,
        "certId": d.certificate_id, "certName": cert.certificate_name if cert else "—",
        "primaryDomain": cert.primary_domain if cert else "—",
        "serverId": d.server_id, "serverName": server.server_name if server else "—",
        "taskId": d.task_id, "version": d.release_version, "prevVersion": d.prev_version or None,
        "checksum": d.checksum_sha256.split(":")[0],
        "deployStatus": d.deploy_status,
        "nginxCheck": d.nginx_check_status or "—", "healthCheck": d.health_check_status or "—",
        "currentStep": d.current_step or None, "error": d.error_message or None,
        "deployTime": d.deploy_time.strftime("%Y-%m-%d %H:%M:%S") if d.deploy_time else None,
        "rollbackTime": d.rollback_time.strftime("%Y-%m-%d %H:%M:%S") if d.rollback_time else None,
        "createTime": d.create_time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    if with_steps:
        steps = DeploymentStep.objects.filter(deployment_id=d.id).order_by("step_no")
        data["steps"] = [{
            "stepNo": s.step_no, "code": s.step_code, "status": s.step_status,
            "output": s.output, "durationMs": s.duration_ms,
            "startedAt": s.started_at.strftime("%H:%M:%S") if s.started_at else None,
        } for s in steps]
    return data


class DeploymentViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {
        "list": "cert:deployment:view", "retrieve": "cert:deployment:view",
        "rollback": "cert:deployment:rollback",
    }

    def list(self, request):
        qs = Deployment.all_objects.all().order_by("-id")
        qp = request.query_params
        if qp.get("tab") == "SUCCESS":
            qs = qs.filter(deploy_status="SUCCESS")
        elif qp.get("tab") == "ROLLED_BACK":
            qs = qs.filter(deploy_status="ROLLED_BACK")
        elif qp.get("tab") == "FAILED":
            qs = qs.filter(deploy_status="FAILED")
        if qp.get("server_id"):
            qs = qs.filter(server_id=qp["server_id"])
        if q := qp.get("search", "").strip():
            from django.db.models import Q

            qs = qs.filter(Q(deploy_no__icontains=q) | Q(release_version__icontains=q))
        from apps.cscm.views_task import _page

        items, total, page_no, page_size = _page(request, qs)
        return Response(ok({"list": [deployment_payload(d) for d in items],
                            "total": total, "page": page_no, "page_size": page_size}))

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
        """回滚到此版本（docs：仅成功部署、有更早版本；nginx -t 必须通过）。"""
        d = Deployment.all_objects.filter(pk=pk).first()
        if not d:
            raise BizError(404, "SYS.NOT_FOUND", "部署记录不存在")
        if d.deploy_status != "SUCCESS":
            raise BizError(400, "DEPLOY.NOT_ROLLBACKABLE", "仅部署成功的记录可回滚")
        task = submit("CERT_ROLLBACK", f"回滚 {d.deploy_no} → {d.prev_version}",
                      params={"deploymentId": d.id}, trigger="manual", user=request.user,
                      deployment_id=d.id, certificate_id=d.certificate_id)
        return Response(ok({"taskId": task.id, "taskNo": task.task_no}, "TASK.ACCEPTED"), status=202)
