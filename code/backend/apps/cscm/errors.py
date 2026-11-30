"""CSCM 业务错误码（docs/api.html 错误码表 3001-3015）。"""
from apps.common.exceptions import BizError


def err(code: int, msg_code: str, message: str = "", data=None) -> BizError:
    return BizError(code, msg_code, message, data)


TASK_ALREADY_RUNNING = (3001, "TASK.ALREADY_RUNNING", "已有进行中的同类任务")
SERVER_NOT_FOUND = (3002, "SERVER.NOT_FOUND", "服务器不存在")
SERVER_IN_USE = (3003, "SERVER.IN_USE", "服务器存在关联资源，无法删除")
DOMAIN_TAKEN = (3004, "CERT.DOMAIN_TAKEN", "域名已被其他有效证书覆盖")
DOMAIN_IN_USE = (3005, "DOMAIN.IN_USE", "域名已被证书覆盖，请先处理证书")
CERT_HAS_DEPLOY = (3006, "CERT.HAS_DEPLOY", "证书存在生效的部署记录")
PROVIDER_IN_USE = (3007, "PROVIDER.IN_USE", "DNS 服务商已关联域名")
HOST_KEY_MISMATCH = (3008, "SERVER.HOST_KEY_MISMATCH", "Host Key 指纹与服务端不一致")
SSH_AUTH_FAILED = (3009, "SERVER.SSH_AUTH_FAILED", "SSH 认证失败")
SERVER_DISABLED = (3010, "SERVER.DISABLED", "服务器已禁用")
CERT_NOT_ARCHIVED = (3014, "CERT.NOT_ARCHIVED", "仅已归档证书可删除")
REDIS_UNAVAILABLE = (3015, "SYSTEM.REDIS_UNAVAILABLE", "任务服务暂不可用，请稍后重试")
