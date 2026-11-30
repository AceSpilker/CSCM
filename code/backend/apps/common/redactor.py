"""日志脱敏 Redactor（docs/backend.html 日志与脱敏 · docs/security.html 敏感信息进日志）。

所有写入任务日志 / 审计日志 / 应用日志的文本先经过这里：
- PEM 私钥块整体替换为 [REDACTED PRIVATE KEY]；
- password / token / secret / private_key / passphrase / access_key 等字段的值替换为 ***（dict 递归、JSON 文本、key=value 三种形态）；
- Authorization: Bearer xxx 与 URL 中的 key= / token= 查询参数同样掩码。
单元测试见 apps/common/tests/test_redactor.py（用真实格式的假私钥验证）。
"""
import json
import logging
import re

PRIVATE_KEY_RE = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S)

SENSITIVE_KEYS = (
    "password", "passwd", "pwd", "token", "access_token", "refresh_token", "api_token", "secret",
    "client_secret", "secret_key", "secretkey", "private_key", "privatekey", "private_key_pem",
    "passphrase", "access_key", "accesskey", "access_key_id", "apikey", "api_key", "authorization",
    "webhook", "credential", "credentials", "configjson", "config_json",
)

_KEYS_ALT = "|".join(re.escape(k) for k in SENSITIVE_KEYS)
# 裸文本形态不含 authorization：其值形如 "Bearer <token>"，交给 _BEARER_RE 处理以免只掩掉 Bearer 字样
_BARE_KEYS_ALT = "|".join(re.escape(k) for k in SENSITIVE_KEYS if k != "authorization")
# JSON 形态："private_key": "-----BEGIN ..." / 'token': 'abc'
_JSON_KV_RE = re.compile(rf'(?i)(["\'](?:{_KEYS_ALT})["\']\s*[:=]\s*)("(?:[^"\\]|\\.)*"|\'[^\']*\'|[^\s,}}\]]+)')
# 裸 key=value / key: value（命令行、INI、日志片段）
_BARE_KV_RE = re.compile(rf"(?i)\b((?:{_BARE_KEYS_ALT})\s*[:=]\s*)(?!\*\*\*)[^\s,;&\"']+")
_BEARER_RE = re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]+")
_URL_QUERY_RE = re.compile(r"(?i)([?&](?:key|token|secret|access_token|sig|signature)=)(?!\*\*\*)[^&\s\"']+")
_MASK = "***"


def redact(text) -> str:
    """文本脱敏：非字符串先尝试 JSON 序列化；始终返回字符串。"""
    if text is None:
        return ""
    if not isinstance(text, str):
        try:
            text = json.dumps(text, ensure_ascii=False)
        except Exception:  # noqa: BLE001 不可序列化对象退回 str()
            text = str(text)
    if not text:
        return ""
    text = PRIVATE_KEY_RE.sub("[REDACTED PRIVATE KEY]", text)
    text = _JSON_KV_RE.sub(lambda m: m.group(1) + f'"{_MASK}"', text)
    text = _BARE_KV_RE.sub(lambda m: m.group(1) + _MASK, text)
    text = _BEARER_RE.sub(lambda m: m.group(1) + _MASK, text)
    text = _URL_QUERY_RE.sub(lambda m: m.group(1) + _MASK, text)
    return text


def redact_obj(value, _depth: int = 0):
    """对象脱敏：递归 dict / list，敏感键的值替换为 ***（用于审计请求体、任务 params 快照）。"""
    if _depth > 8:
        return "…"
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if str(k).lower() in SENSITIVE_KEYS:
                out[k] = _MASK
            elif isinstance(v, str) and PRIVATE_KEY_RE.search(v):
                out[k] = redact(v)
            else:
                out[k] = redact_obj(v, _depth + 1)
        return out
    if isinstance(value, (list, tuple)):
        return [redact_obj(v, _depth + 1) for v in value]
    if isinstance(value, str):
        return redact(value)
    return value


class RedactingFilter(logging.Filter):
    """日志过滤器：记录写入前对消息与异常文本脱敏（与 TraceIdFilter 叠加使用）。"""

    def filter(self, record):
        try:
            msg = record.getMessage()
            cleaned = redact(msg)
            if cleaned != msg:
                record.msg = cleaned
                record.args = ()
            if record.exc_info and record.exc_text:
                record.exc_text = redact(record.exc_text)
        except Exception:  # noqa: BLE001 脱敏失败不丢日志
            return True
        return True

