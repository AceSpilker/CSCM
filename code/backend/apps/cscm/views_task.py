"""任务中心接口（docs/api.html 任务）：列表 / 详情 / 轮询（logs 增量）/ 重试 / 取消。"""
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.common.exceptions import BizError, ParamInvalid
from apps.common.permissions import RbacPermission
from apps.common.response import ok
from apps.cscm.models import SslTask
from apps.cscm.tasks.framework import append_log, task_payload

FINAL = ("SUCCESS", "FAILED", "SKIPPED", "CANCELLED")
RETRYABLE = ("FAILED",)


class TaskViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {
        "list": "ops:task:view", "retrieve": "ops:task:view", "logs": "ops:task:view",
        "retry": "ops:task:retry", "cancel": "ops:task:cancel",
    }

    def list(self, request):
        qs = SslTask.objects.all().order_by("-id")
        qp = request.query_params
        if qp.get("task_type"):
            qs = qs.filter(task_type=qp["task_type"])
        if qp.get("task_status"):
            qs = qs.filter(task_status=qp["task_status"])
        elif qp.get("tab") == "FAILED":
            qs = qs.filter(task_status="FAILED")
        if qp.get("cert_id"):
            qs = qs.filter(certificate_id=qp["cert_id"])
        if qp.get("server_id"):
            qs = qs.filter(server_id=qp["server_id"])
        if q := qp.get("search", "").strip():
            from django.db.models import Q

            qs = qs.filter(Q(task_no__icontains=q) | Q(task_name__icontains=q))
        if qp.get("start_time") and qp.get("end_time"):
            qs = qs.filter(create_time__range=(qp["start_time"], qp["end_time"]))
        from apps.common.exceptions import HTTP_ALIGNED_CODES  # noqa: F401

        page = _page(request, qs)
        items, total, page_no, page_size = page
        return Response(ok({"list": [task_payload(t) for t in items],
                            "total": total, "page": page_no, "page_size": page_size}))

    def retrieve(self, request, pk=None):
        task = SslTask.objects.filter(pk=pk).first()
        if not task:
            raise err(404, "SYS.NOT_FOUND", "任务不存在")
        after = int(request.query_params.get("logs_after", -1))
        return Response(ok(task_payload(task, with_steps=True, with_logs_after=after)))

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
        """重试失败任务（docs：重试用原参数重新投递，计数累加）。"""
        task = SslTask.objects.filter(pk=pk).first()
        if not task:
            raise err(404, "SYS.NOT_FOUND", "任务不存在")
        if task.task_status not in RETRYABLE:
            raise BizError(400, "TASK.NOT_RETRYABLE", "仅失败任务可重试")
        if task.retry_count >= task.max_retry:
            raise BizError(400, "TASK.RETRY_EXHAUSTED",
                           f"已达到最大重试次数（{task.max_retry}），请人工排查后重试")
        active = ("PENDING", "QUEUED", "RUNNING", "RETRYING")
        dup = SslTask.objects.filter(task_type=task.task_type, task_status__in=active).first()
        if dup:
            raise BizError(3001, "TASK.ALREADY_RUNNING", "已有进行中的同类任务",
                           data={"task_id": dup.id, "task_no": dup.task_no})
        task.task_status = "QUEUED"
        task.error_message = ""
        task.error_code = ""
        task.save(update_fields=["task_status", "error_message", "error_code", "update_time"])
        append_log(task.id, f"人工重试（{getattr(request.user, 'username', '?')}）", level="WARN")
        from celery import current_app

        result = current_app.send_task(f"cscm.tasks.jobs.{task.task_type.lower()}",
                                       args=[task.id], queue=task.queue)
        task.celery_task_id = result.id
        task.save(update_fields=["celery_task_id", "update_time"])
        return Response(ok(task_payload(task), "TASK.ACCEPTED"))

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        task = SslTask.objects.filter(pk=pk).first()
        if not task:
            raise err(404, "SYS.NOT_FOUND", "任务不存在")
        if task.task_status in FINAL:
            raise BizError(400, "TASK.FINISHED", "任务已进入终态，不能取消")
        if task.celery_task_id:
            from celery import current_app

            current_app.control.revoke(task.celery_task_id, terminate=False)
        task.task_status = "CANCELLED"
        task.end_time = timezone.now()
        task.save(update_fields=["task_status", "end_time", "update_time"])
        append_log(task.id, f"任务取消（{getattr(request.user, 'username', '?')}）", level="WARN")
        return Response(ok(task_payload(task)))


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
