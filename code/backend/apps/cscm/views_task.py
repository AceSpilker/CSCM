"""任务中心接口（docs/api.html 任务）：列表 / 详情 / 轮询（logs 增量）/ 重试 / 取消。"""
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from django.db.models import Count

from apps.common.exceptions import BizError
from apps.common.permissions import RbacPermission
from apps.common.response import ok
from apps.cscm.models import SslTask
from apps.cscm.services.tasks import cancel_task, retry_task
from apps.cscm.tasks.framework import accepted, task_payload


def _task_counts(base) -> dict:
    raw = {r["task_status"]: r["n"] for r in base.values("task_status").annotate(n=Count("id"))}
    return {"ALL": sum(raw.values()), "ACTIVE": sum(raw.get(k, 0) for k in ("PENDING", "QUEUED", "RUNNING", "RETRYING")),
            "SUCCESS": raw.get("SUCCESS", 0), "FAILED": raw.get("FAILED", 0), "DONE": raw.get("CANCELLED", 0) + raw.get("SKIPPED", 0)}


class TaskViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {
        "list": "ops:task:view", "retrieve": "ops:task:view", "logs": "ops:task:view",
        "retry": "ops:task:retry", "cancel": "ops:task:cancel", "retry_all": "ops:task:retry",
    }

    def list(self, request):
        """任务列表（原型 /tasks）：标签 全部 / 等待执行中 / 成功 / 失败 / 取消跳过 + 类型筛选 + 计数。"""
        from django.db.models import Q

        base = SslTask.objects.all()
        qs = base.order_by("-id")
        qp = request.query_params
        if qp.get("task_type"):
            qs = qs.filter(task_type=qp["task_type"])
        tab = qp.get("tab", "ALL")
        if tab == "ACTIVE":
            qs = qs.filter(task_status__in=("PENDING", "QUEUED", "RUNNING", "RETRYING"))
        elif tab == "SUCCESS":
            qs = qs.filter(task_status="SUCCESS")
        elif tab == "FAILED":
            qs = qs.filter(task_status="FAILED")
        elif tab == "DONE":
            qs = qs.filter(task_status__in=("CANCELLED", "SKIPPED"))
        elif qp.get("task_status"):
            qs = qs.filter(task_status=qp["task_status"])
        if qp.get("cert_id"):
            qs = qs.filter(certificate_id=qp["cert_id"])
        if qp.get("server_id"):
            qs = qs.filter(server_id=qp["server_id"])
        if q := qp.get("search", "").strip():
            qs = qs.filter(Q(task_no__icontains=q) | Q(task_name__icontains=q))
        if qp.get("start_time") and qp.get("end_time"):
            qs = qs.filter(create_time__range=(qp["start_time"], qp["end_time"]))
        page = _page(request, qs)
        items, total, page_no, page_size = page
        return Response(ok({"list": [task_payload(t) for t in items],
                            "total": total, "page": page_no, "page_size": page_size, "counts": _task_counts(base)}))

    @action(detail=False, methods=["get"])
    def summary(self, request):
        """各状态数量（docs/api.html GET /tasks/summary/，供列表页签计数与侧栏角标）。"""
        return Response(ok(_task_counts(SslTask.objects.all())))

    @action(detail=False, methods=["post"], url_path="retry_all")
    def retry_all(self, request):
        """重试全部失败任务（原型「重试全部失败任务」）：为每个失败任务各建一条新任务，原任务保留。"""
        ids = list(SslTask.objects.filter(task_status="FAILED").order_by("id").values_list("id", flat=True))
        created = []
        for tid in ids:
            try:
                created.append(retry_task(SslTask.objects.filter(pk=tid).first(), request.user).task_no)
            except BizError:
                continue
        return Response(ok({"count": len(created), "taskNos": created[:50]}, "TASK.ACCEPTED"), status=202)

    def retrieve(self, request, pk=None):
        task = SslTask.objects.filter(pk=pk).first()
        if not task:
            raise err(404, "SYS.NOT_FOUND", "任务不存在")
        after = int(request.query_params.get("logs_after", -1))
        return Response(ok(task_payload(task, with_steps=True, with_logs_after=after, with_names=True)))

    @action(detail=True, methods=["get"])
    def logs(self, request, pk=None):
        task = SslTask.objects.filter(pk=pk).first()
        if not task:
            raise err(404, "SYS.NOT_FOUND", "任务不存在")
        after = int(request.query_params.get("after_id", -1))
        data = task_payload(task, with_logs_after=after)
        return Response(ok({"logs": data["logs"], "taskStatus": task.task_status}))

    @action(detail=True, methods=["post"])
    def retry(self, request, pk=None):
        """重试失败 / 已取消任务（docs：新建任务继承原参数，原任务保留）→ 202 + 新任务。"""
        task = SslTask.objects.filter(pk=pk).first()
        if not task:
            raise err(404, "SYS.NOT_FOUND", "任务不存在")
        new = retry_task(task, request.user)
        return accepted(new)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        """取消未执行的任务（PENDING / QUEUED / RETRYING）；RUNNING → 3003。"""
        task = SslTask.objects.filter(pk=pk).first()
        if not task:
            raise err(404, "SYS.NOT_FOUND", "任务不存在")
        cancel_task(task, request.user)
        return Response(ok(task_payload(task)))

    @action(detail=True, methods=["get"])
    def steps(self, request, pk=None):
        """部署类任务的步骤记录（等同 deployments/{id}/steps/）。"""
        task = SslTask.objects.filter(pk=pk).first()
        if not task:
            raise err(404, "SYS.NOT_FOUND", "任务不存在")
        return Response(ok({"steps": task_payload(task, with_steps=True)["steps"]}))


def _page(request, qs):
    from rest_framework.pagination import PageNumberPagination

    p = PageNumberPagination()
    p.page_size_query_param = "page_size"
    items = p.paginate_queryset(qs, request)
    return items, p.page.paginator.count, p.page.number, p.get_page_size(request)


def err(*args, **kwargs):
    from apps.common.exceptions import BizError as _BizError

    code, msg_code = args[0], args[1]
    message = args[2] if len(args) > 2 else kwargs.get("message", "")
    return _BizError(code, msg_code, message, kwargs.get("data"))
