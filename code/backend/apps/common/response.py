"""统一响应体（docs/api.html）：{code, msgCode, data}，成功 code=0；dev 附带 msg 文案。"""
from django.conf import settings


def ok(data=None, msg_code="SYS.OK"):
    return {"code": 0, "msgCode": msg_code, "data": data}


def fail(code, msg_code, msg="", data=None):
    body = {"code": code, "msgCode": msg_code, "data": data}
    if msg and getattr(settings, "DEBUG_MSG_TEXT", False):
        body["msg"] = msg
    return body
