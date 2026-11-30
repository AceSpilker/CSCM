"""生产环境：环境变量由部署平台注入，不读 .env 文件。"""
from .base import *  # noqa: F401,F403,E402

DEBUG = False
ALLOWED_HOSTS = env("ALLOWED_HOSTS").split(",") if env("ALLOWED_HOSTS") else []
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
