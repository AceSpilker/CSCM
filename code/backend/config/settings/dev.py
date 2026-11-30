"""开发环境：DEBUG 开、CORS 放行；项目根 .env 自动加载（在 import base 之前）。"""
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent.parent / ".env")

from .base import *  # noqa: F401,F403,E402

DEBUG = True
ALLOWED_HOSTS = ["*"]
CORS_ALLOW_ALL_ORIGINS = True
CORS_ALLOW_CREDENTIALS = True
# dev 响应附带 msg 默认文案，便于联调（docs/api.html）
DEBUG_MSG_TEXT = True
