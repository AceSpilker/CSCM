"""日志接口（docs/api.html 日志 · 通知 · 系统配置）：操作 / 登录 / 任务执行日志。"""
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from django.db.models import Q

from django.db.models import Q

from apps.common.permissions import RbacPermission
from apps.common.response import ok
from apps.cscm.models import TaskLog
from apps.cscm.views_task import _page
from apps.system.models import LoginLog, OperationLog

DT = "%Y-%m-%d %H:%M:%S"


class OperationLogViewSet(viewsets.ViewSet):
    """系统操作日志（sys_operation_log：登录、资源管理、证书操作、配置变更；保留 90 天）。"""

    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {"list": "log:operation:view"}

    def list(self, request):
        qs = OperationLog.objects.all().order_by("-id")
        qp = request.query_params
        if qp.get("module"):
            qs = qs.filter(module=qp["module"])
        if qp.get("user"):
            qs = qs.filter(username__icontains=qp["user"])
        if q := qp.get("search", "").strip():
            qs = qs.filter(Q(path__icontains=q) | Q(params__icontains=q) | Q(username__icontains=q))
        items, total, page_no, page_size = _page(request, qs)
        return Response(ok({"list": [{
            "id": o.id, "time": o.create_time.strftime(DT), "user": o.username or "系统",
            "module": o.module, "method": o.method, "path": o.path, "params": o.params,
            "code": o.code, "ip": o.ip, "costMs": o.cost_ms, "traceId": o.trace_id,
        } for o in items], "total": total, "page": page_no, "page_size": page_size}))


class LoginLogViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {"list": "log:operation:view"}

    def list(self, request):
        qs = LoginLog.objects.all().order_by("-id")
        qp = request.query_params
        if qp.get("username"):
            qs = qs.filter(username__icontains=qp["username"])
        if qp.get("ok") in ("true", "false"):
            qs = qs.filter(ok=(qp["ok"] == "true"))
        items, total, page_no, page_size = _page(request, qs)
        return Response(ok({"list": [{
            "id": l.id, "time": l.create_time.strftime(DT), "username": l.username,
            "ok": l.ok, "msgCode": l.msg_code, "ip": l.ip, "userAgent": l.user_agent,
        } for l in items], "total": total, "page": page_no, "page_size": page_size}))


class TaskLogViewSet(viewsets.ViewSet):
    """任务执行日志：按任务聚合（任务号 / 类型 / 行数 / 最后一条 / 状态）。"""

    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {"list": "log:task:view", "logs": "log:task:view"}

    def list(self, request):
        from apps.cscm.models import SslTask

        qs = SslTask.objects.all().order_by("-id")
        qp = request.query_params
        if qp.get("task_type"):
            qs = qs.filter(task_type=qp["task_type"])
        if q := qp.get("search", "").strip():
            qs = qs.filter(task_no__icontains=q)
        items, total, page_no, page_size = _page(request, qs)
        data = []
        for t in items:
            logs = TaskLog.objects.filter(task_id=t.id).order_by("-seq")
            last = logs.first()
            data.append({
                "taskId": t.id, "taskNo": t.task_no, "taskType": t.task_type,
                "taskStatus": t.task_status, "logLines": logs.count(),
                "lastMessage": (last.message[:160] if last else None),
                "lastTime": last.log_time.strftime(DT) if last else None,
                "createTime": t.create_time.strftime(DT),
            })
        return Response(ok({"list": data, "total": total, "page": page_no, "page_size": page_size}))

    @action(detail=True, methods=["get"])
    def logs(self, request, pk=None):
        from apps.cscm.models import SslTask

        t = SslTask.objects.filter(pk=pk).first()
        if not t:
            raise _err(404, "SYS.NOT_FOUND", "任务不存在")
        rows = TaskLog.objects.filter(task_id=t.id).order_by("seq")
        return Response(ok([{"seq": l.seq, "level": l.level, "step": l.step, "message": l.message,
                             "logTime": l.log_time.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]} for l in rows]))


def _err(*args):
    from apps.common.exceptions import BizError

    return BizError(args[0], args[1], args[2] if len(args) > 2 else "")
