"""CSCM 业务错误码（docs/api.html 错误码表 3001-3015）。

code / msgCode 与文档逐项对齐；默认文案集中登记在 apps/common/msg_codes.py 的 CSCM 分组。
用法：raise err(*CONST, message="可选覆盖文案", data={...})。
"""
from apps.common.exceptions import BizError


def err(code: int, msg_code: str, *default_message, message: str | None = None, data=None) -> BizError:
    """构造业务错误：err(*CONST) 用默认文案；err(*CONST, message="…") 覆盖文案；data 附带明细。"""
    return BizError(code, msg_code, message if message is not None else (default_message[0] if default_message else ""), data)


TASK_ALREADY_RUNNING = (3001, "TASK.ALREADY_RUNNING", "已有进行中的同类任务")
TASK_NOT_RETRYABLE = (3002, "TASK.NOT_RETRYABLE", "任务不可重试")
TASK_NOT_CANCELLABLE = (3003, "TASK.NOT_CANCELLABLE", "任务已开始执行，不能取消")
DOMAIN_ALREADY_COVERED = (3004, "CERT.DOMAIN_ALREADY_COVERED", "域名已被另一张未归档证书覆盖")
DOMAIN_NOT_SAME_SERVER = (3005, "CERT.DOMAIN_NOT_SAME_SERVER", "同一张证书的域名必须属于同一台服务器")
CERT_HAS_ACTIVE_DEPLOYMENT = (3006, "CERT.HAS_ACTIVE_DEPLOYMENT", "证书存在生效中的部署")
PRECHECK_FAILED = (3007, "CERT.PRECHECK_FAILED", "申请前预检未通过")
HOST_KEY_MISMATCH = (3008, "SERVER.HOST_KEY_MISMATCH", "SSH Host Key 指纹与登记值不一致，连接被拒绝")
CONFIRM_REQUIRED = (3009, "COMMON.CONFIRM_REQUIRED", "该操作需要二次确认")
HAS_RELATIONS = (3010, "SERVER.HAS_RELATIONS", "对象仍存在关联资源，无法删除")
DNS_CREDENTIAL_INVALID = (3011, "DNS.CREDENTIAL_INVALID", "DNS 服务商凭证测试失败")
DNS_ZONE_NOT_MATCHED = (3012, "DNS.ZONE_NOT_MATCHED", "凭证账号下找不到该域名的解析 Zone")
SERVER_OFFLINE = (3013, "DEPLOY.SERVER_OFFLINE", "目标服务器 SSH 不通，拒绝创建部署任务")
STATUS_INVALID = (3014, "RESOURCE.STATUS_INVALID", "对象当前状态不允许该操作")
REDIS_UNAVAILABLE = (3015, "SYSTEM.REDIS_UNAVAILABLE", "任务服务暂不可用，请稍后重试")

# 不在 CSCM 表内的业务拒绝：沿用通用段 1001（业务规则拒绝），msgCode 自行命名
SSH_AUTH_FAILED = (1001, "SSH.AUTH_FAILED", "SSH 认证失败")

# 不可自动重试的错误分类（docs/workflows 异常处理矩阵）
NON_RETRYABLE_CODES = frozenset({
    "SERVER.HOST_KEY_MISMATCH", "SSH.AUTH_FAILED", "SYS.NOT_FOUND", "CERT.PRECHECK_FAILED", "ACME.RATE_LIMIT",
})
