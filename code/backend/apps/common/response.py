"""统一响应体（docs/api.html）：{code, msgCode, data}，成功 code=0；dev 附带 msg 文案。"""
from django.conf import settings


def ok(data=None, msg_code="SYS.OK"):
    return {"code": 0, "msgCode": msg_code, "data": data}


def fail(code, msg_code, msg="", data=None):
    body = {"code": code, "msgCode": msg_code, "data": data}
    if msg and getattr(settings, "DEBUG_MSG_TEXT", False):
        body["msg"] = msg
    return body


def lt(v):
    """展示用时间：USE_TZ=True 时 ORM 返回 UTC aware 时间，统一转当前时区（Asia/Shanghai）后再 strftime。"""
    from django.utils import timezone

    from datetime import datetime

    return timezone.localtime(v) if isinstance(v, datetime) and timezone.is_aware(v) else v
