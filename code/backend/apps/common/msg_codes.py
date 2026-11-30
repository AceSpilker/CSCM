"""msgCode → 默认中文文案（dev 联调用；生产前端按 msgCode 走 i18n）。"""

MSGS = {
    "SYS.OK": "成功",
    "SYS.PARAM_INVALID": "参数校验失败",
    "SYS.NOT_FOUND": "资源不存在",
    "SYS.INVALID": "参数不合法",
    "SYS.METHOD_NOT_ALLOWED": "请求方法不允许",
    "SYS.TOO_MANY_REQUESTS": "请求过于频繁",
    "SYS.API_ERROR": "接口异常",
    "SYS.SERVER_ERROR": "服务器内部错误",
    "AUTH.UNAUTHORIZED": "未登录或凭证无效",
    "AUTH.TOKEN_EXPIRED": "登录已过期",
    "AUTH.PERMISSION_DENIED": "无权限执行该操作",
    "AUTH.LOGIN_FAILED": "用户名或密码错误",
    "AUTH.CAPTCHA_INVALID": "验证码错误或已过期",
    "AUTH.LOCKED": "连续失败次数过多，账号已临时锁定",
    "AUTH.ACCOUNT_DISABLED": "账号已停用",
    "AUTH.REFRESH_INVALID": "刷新凭证无效",
}
