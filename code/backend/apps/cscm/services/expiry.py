"""到期级别（docs/workflows.html「到期级别 expiry_level，派生值」）：

    剩余有效期   级别       展示     通知
    > 30 天      NORMAL     正常     不通知
    15～30 天    REMIND     提醒     WARN
    7～14 天     WARN       警告     WARN
    1～6 天      CRITICAL   严重警告 CRITICAL
    ≤ 0 天       EXPIRED    已过期   CRITICAL

由每日扫描（scan_expiry）与每次证书解析后重新计算；status 为 PENDING 时为空，ARCHIVED 不参与统计。
全系统只在这里定义阈值，接口 / 任务 / 统计口径统一引用，避免多处各写一份造成不一致。
"""
from django.utils import timezone

LEVELS = ("NORMAL", "REMIND", "WARN", "CRITICAL", "EXPIRED")
LEVEL_LABEL = {"NORMAL": "正常", "REMIND": "提醒", "WARN": "警告", "CRITICAL": "严重警告", "EXPIRED": "已过期"}
# 各级别的通知级别（docs：REMIND / WARN → WARN；CRITICAL / EXPIRED → CRITICAL）
LEVEL_SEVERITY = {"NORMAL": "", "REMIND": "WARN", "WARN": "WARN", "CRITICAL": "CRITICAL", "EXPIRED": "CRITICAL"}
# 需要关注（"即将到期"统计口径：REMIND + WARN + CRITICAL）
ATTENTION = ("REMIND", "WARN", "CRITICAL")


def remaining_days(not_after, today=None):
    if not not_after:
        return None
    return (not_after.date() - (today or timezone.localdate())).days


def expiry_level(not_after, today=None) -> str:
    """按 docs 阈值计算级别；not_after 为空（尚未签发）返回空串。"""
    if not not_after:
        return ""
    days = remaining_days(not_after, today)
    if days <= 0:
        return "EXPIRED"
    if days <= 6:
        return "CRITICAL"
    if days <= 14:
        return "WARN"
    if days <= 30:
        return "REMIND"
    return "NORMAL"
