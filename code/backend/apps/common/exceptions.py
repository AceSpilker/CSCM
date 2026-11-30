"""业务异常与全局异常处理（docs/api.html：BizError → HTTP 200 + 业务码；422 → data.errors[]）。"""
import logging

from django.conf import settings
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework import exceptions as drf_exc
from rest_framework.response import Response
from rest_framework.views import set_rollback

from .response import fail


# 与 HTTP 状态对齐的业务码（docs/api.html：401/403/404/422/429/500 按状态返回，其余 HTTP 200）
HTTP_ALIGNED_CODES = {401, 403, 404, 405, 422, 429, 500}   # docs/api.html：其余业务码一律 HTTP 200 + code


class BizError(Exception):
    """业务错误：HTTP 200 + 业务码；message 仅供 dev 联调与日志。"""

    def __init__(self, code: int, msg_code: str, message: str = "", data=None):
        super().__init__(message)
        self.code = code
        self.msg_code = msg_code
        self.message = message
        self.data = data


# 系统级业务码（docs/api.html 错误码表；CSCM 业务码 3001-3015 在 apps/cscm/errors.py）
class ParamInvalid(BizError):
    def __init__(self, message="参数校验失败", errors=None):
        super().__init__(422, "SYS.PARAM_INVALID", message, data={"errors": errors or []})


class Unauthorized(BizError):
    def __init__(self, msg_code="AUTH.UNAUTHORIZED", message="未登录或凭证无效"):
        super().__init__(401, msg_code, message)


def exception_handler(exc, context):
    """DRF 异常 → 统一响应体：业务错误 200、校验错误 422、权限 / 不存在按 HTTP 状态。"""
    if isinstance(exc, BizError):
        return Response(fail(exc.code, exc.msg_code, exc.message, exc.data),
                        status=exc.code if exc.code in HTTP_ALIGNED_CODES else 200)
    if isinstance(exc, drf_exc.ValidationError):
        errors = []
        if isinstance(exc.detail, dict):
            for field, msgs in exc.detail.items():
                for m in (msgs if isinstance(msgs, list) else [msgs]):
                    errors.append({"field": field, "msgCode": getattr(m, "code", "SYS.INVALID") or "SYS.INVALID",
                                   "msg": str(m)})
        else:
            for m in exc.detail:
                errors.append({"field": "non_field_error", "msgCode": "SYS.INVALID", "msg": str(m)})
        return Response(fail(422, "SYS.PARAM_INVALID", "参数校验失败", {"errors": errors}), status=422)
    if isinstance(exc, Http404):
        return Response(fail(404, "SYS.NOT_FOUND", "资源不存在"), status=404)
    if isinstance(exc, (DjangoPermissionDenied, drf_exc.PermissionDenied)):
        return Response(fail(403, "AUTH.PERMISSION_DENIED", "无权限执行该操作"), status=403)
    if isinstance(exc, drf_exc.NotAuthenticated):
        return Response(fail(401, "AUTH.UNAUTHORIZED", "未登录或凭证无效"), status=401)
    if isinstance(exc, drf_exc.AuthenticationFailed):
        code = getattr(exc, "detail", {}).get("msgCode") if hasattr(exc.detail, "get") else None
        return Response(fail(401, code or "AUTH.TOKEN_EXPIRED", "登录已过期"), status=401)
    if isinstance(exc, drf_exc.MethodNotAllowed):
        return Response(fail(405, "SYS.METHOD_NOT_ALLOWED", "请求方法不允许"), status=405)
    if isinstance(exc, drf_exc.Throttled):
        return Response(fail(429, "SYS.TOO_MANY_REQUESTS", "请求过于频繁"), status=429)
    if isinstance(exc, drf_exc.APIException):
        return Response(fail(exc.status_code, "SYS.API_ERROR", str(exc.detail)), status=exc.status_code)
    if isinstance(exc, ValueError):
        # 凭证解密等业务层校验失败：500 + msg（DEBUG 便于定位）
        set_rollback()
        return Response(fail(500, "SYS.SERVER_ERROR", str(exc)), status=500)
    # 其余未知异常：500 JSON + 交还日志通道（DEBUG 页面无法用于 API 联调）
    set_rollback()
    if getattr(settings, "DEBUG", False):
        logger = logging.getLogger("django.request")
        logger.exception("unhandled API exception", exc_info=exc)
    return Response(fail(500, "SYS.SERVER_ERROR", "服务器内部错误"), status=500)
