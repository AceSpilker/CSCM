"""中间件链：trace_id 注入（日志与响应头）→ 操作日志（docs/backend.html 日志与脱敏）。"""
import json
import logging
import threading
import time
import uuid

from django.conf import settings

logger = logging.getLogger("apps.operation")

# 需要脱敏的参数键（docs/security.html：password/token/secret/private_key/passphrase）
MASK_KEYS = {"password", "passwd", "secret", "token", "private_key", "privatekey", "passphrase", "code"}

TRACE_HEADER = "X-Trace-Id"


class TraceIdFilter(logging.Filter):
    def filter(self, record):
        from .middleware import get_trace_id

        record.trace_id = get_trace_id()
        return True


_local = threading.local()


def get_trace_id():
    return getattr(_local, "trace_id", None) or "-"


def set_trace_id(tid):
    _local.trace_id = tid


class TraceIdMiddleware:
    """请求进入时生成 trace_id（优先取上游 X-Trace-Id），写日志 MDC 并回写响应头。"""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        tid = request.headers.get(TRACE_HEADER) or uuid.uuid4().hex[:16]
        set_trace_id(tid)
        try:
            response = self.get_response(request)
        finally:
            set_trace_id(None)
        response[TRACE_HEADER] = tid
        return response


def _mask(value):
    """params 脱敏：命中 MASK_KEYS 的字段值替换为 ***（递归 dict/list，最多 4KB）。"""
    if isinstance(value, dict):
        return {k: ("***" if str(k).lower() in MASK_KEYS else _mask(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [_mask(v) for v in value]
    return value


class OperationLogMiddleware:
    """写操作（POST/PUT/PATCH/DELETE）记 sys_operation_log：用户 / 模块 / 路径 / 脱敏参数 / 结果 / 耗时。"""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method not in ("POST", "PUT", "PATCH", "DELETE") or not request.path.startswith("/api/"):
            return self.get_response(request)
        start = time.monotonic()
        response = self.get_response(request)
        try:
            self._write(request, response, int((time.monotonic() - start) * 1000))
        except Exception:  # noqa: BLE001 审计失败不影响主请求
            logger.warning("operation log write failed", exc_info=True)
        return response

    def _write(self, request, response, cost_ms):
        from apps.system.models import OperationLog

        params = ""
        if request.body:
            try:
                params = json.dumps(_mask(json.loads(request.body)), ensure_ascii=False)[:4000]
            except Exception:  # noqa: BLE001 非 JSON 体（表单 / 文件）记空
                params = ""
        user = getattr(request, "user", None)
        # 统一响应 {code,msgCode}：业务失败时 HTTP 仍为 200，须读取响应体业务码才能正确审计结果
        biz_code = ""
        try:
            if getattr(response, "content", None) and "application/json" in response.get("Content-Type", ""):
                body = json.loads(response.content.decode("utf-8"))
                if isinstance(body, dict) and body.get("code") not in (None, 0, "0"):
                    biz_code = str(body.get("code"))
        except Exception:  # noqa: BLE001 流式 / 非 JSON 响应忽略
            biz_code = ""
        OperationLog.objects.create(
            user_id=getattr(user, "id", None) if user and user.is_authenticated else None,
            username=getattr(user, "username", "") if user and user.is_authenticated else "",
            module=request.path.split("/")[3] if request.path.count("/") >= 3 else "",
            method=request.method,
            path=request.path,
            params=params,
            code=response.status_code,
            biz_code=biz_code,
            ip=request.META.get("REMOTE_ADDR", ""),
            cost_ms=cost_ms,
            trace_id=get_trace_id(),
        )
