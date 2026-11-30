"""认证辅助：验证码（SVG）、登录锁定、JWT 签发（docs/api.html 认证约定 + modules 登录保护）。"""
import base64
import io
import random
import uuid

from django.core.cache import cache
from django.conf import settings
from rest_framework_simplejwt.tokens import RefreshToken

CAPTCHA_TTL = 300
ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def captcha_key() -> str:
    return uuid.uuid4().hex


def new_captcha() -> tuple[str, str]:
    """生成 (key, image_data_url)。答案存 Redis（cscm: 前缀由缓存框架统一加）。"""
    code = "".join(random.choices(ALPHABET, k=4))
    key = captcha_key()
    cache.set(f"auth:captcha:{key}", code, CAPTCHA_TTL)
    return key, _svg_data_url(code)


def verify_captcha(key: str, code: str) -> bool:
    if not key or not code:
        return False
    saved = cache.get(f"auth:captcha:{key}")
    cache.delete(f"auth:captcha:{key}")
    return bool(saved) and saved.upper() == code.strip().upper()


def _svg_data_url(code: str) -> str:
    """无第三方依赖的 SVG 验证码：随机旋转字符 + 干扰线。"""
    parts = []
    x = 14
    for ch in code:
        angle = random.randint(-25, 25)
        color = random.choice(["#3d63f5", "#7b61ff", "#0ea5e9", "#12b76a"])
        parts.append(
            f'<text x="{x}" y="30" font-family="Georgia" font-size="24" fill="{color}" '
            f'transform="rotate({angle} {x + 8} 24)">{ch}</text>')
        x += 26
    lines = "".join(
        f'<line x1="{random.randint(0, 110)}" y1="{random.randint(0, 40)}" '
        f'x2="{random.randint(0, 110)}" y2="{random.randint(0, 40)}" '
        f'stroke="#d8dfea" stroke-width="1"/>' for _ in range(4))
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="118" height="40" viewBox="0 0 118 40">'
           f'<rect width="118" height="40" fill="#f4f6fb"/>{lines}{"".join(parts)}</svg>')
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def fail_key(username: str) -> str:
    return f"auth:fail:{username}"


def login_locked(username: str) -> bool:
    """连续失败 LOGIN_FAIL_LIMIT 次锁定 LOGIN_LOCK_MINUTES 分钟（docs：5 次 / 15 分钟）。"""
    fails = cache.get(fail_key(username), 0)
    limit = getattr(settings, "LOGIN_FAIL_LIMIT", 5)
    return bool(fails and int(fails) >= limit)


def record_login_fail(username: str):
    key = fail_key(username)
    fails = int(cache.get(key, 0)) + 1
    cache.set(key, fails, getattr(settings, "LOGIN_LOCK_MINUTES", 15) * 60)
    return fails


def clear_login_fail(username: str):
    cache.delete(fail_key(username))


def issue_tokens(user) -> dict:
    """签发 {token, refreshToken}（docs/api.html：access 2 小时、refresh 7 天、轮换 + 黑名单）。"""
    refresh = RefreshToken.for_user(user)
    return {"token": str(refresh.access_token), "refreshToken": str(refresh)}


def invalidate_sessions(user) -> int:
    """使指定用户的全部旧会话失效（docs/modules.html：重置密码后旧会话失效）：
    把该用户所有已签发的 refresh token 加入黑名单，access token 到期（2 小时）后自然失效。"""
    from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

    n = 0
    for token in OutstandingToken.objects.filter(user=user):
        _, created = BlacklistedToken.objects.get_or_create(token=token)
        n += 1
    return n
