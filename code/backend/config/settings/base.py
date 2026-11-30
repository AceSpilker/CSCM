"""Django 基础配置（docs：概览 D1-D14 · 后端设计 · 开发环境）。连接参数一律读环境变量。"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent


def env(key, default=""):
    return os.environ.get(key, default)


def env_bool(key, default="false"):
    return os.environ.get(key, default).strip().lower() in ("1", "true", "yes", "on")


def env_int(key, default):
    try:
        return int(os.environ.get(key, default))
    except (TypeError, ValueError):
        return default


SECRET_KEY = env("SECRET_KEY", "dev-insecure-secret-key-change-me")
DEBUG = False
ALLOWED_HOSTS: list = []

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # 三方
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "django_filters",
    "drf_spectacular",
    "corsheaders",
    "django_celery_beat",
    "django_celery_results",
    # CSCM 应用（docs/backend.html：接口层 / 业务层 / 领域层只按此三层新增）
    "apps.common",
    "apps.system",
    "apps.cscm",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    # CSCM 中间件链：trace_id → 操作日志
    "apps.common.middleware.TraceIdMiddleware",
    "apps.common.middleware.OperationLogMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]

# ---- MySQL（dev = NAS 共享实例 192.168.5.88:3306，库 cscm_dev）----
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": env("MYSQL_DATABASE", "cscm_dev"),
        "USER": env("MYSQL_USER", "cscm"),
        "PASSWORD": env("MYSQL_PASSWORD", ""),
        "HOST": env("MYSQL_HOST", "192.168.5.88"),
        "PORT": env("MYSQL_PORT", "3306"),
        "OPTIONS": {"charset": "utf8mb4"},
        "CONN_MAX_AGE": 60,
        "TEST": {"NAME": env("MYSQL_TEST_DATABASE", "test_cscm_dev")},
    }
}

# ---- Redis（dev = NAS 共享实例，CSCM 认领 DB 9，键前缀 cscm:）----
REDIS_URL = env("REDIS_URL", "")
CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": REDIS_URL,
        "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient"},
        "KEY_PREFIX": env("CSCM_REDIS_PREFIX", "cscm"),
        "TIMEOUT": 300,
    }
}

AUTH_USER_MODEL = "system.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "zh-hans"
TIME_ZONE = "Asia/Shanghai"
USE_I18N = True
# docs D11：UTC 存储，前端按浏览器时区展示
USE_TZ = True
STATIC_URL = "static/"
MEDIA_ROOT = BASE_DIR / "uploads"
MEDIA_URL = "media/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---- DRF（docs/api.html 通用约定）----
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ("rest_framework_simplejwt.authentication.JWTAuthentication",),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_FILTER_BACKENDS": ("django_filters.rest_framework.DjangoFilterBackend",),
    "DEFAULT_PAGINATION_CLASS": "apps.common.pagination.StandardPagination",
    "PAGE_SIZE": 20,
    "EXCEPTION_HANDLER": "apps.common.exceptions.exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": __import__("datetime").timedelta(hours=2),
    "REFRESH_TOKEN_LIFETIME": __import__("datetime").timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
}

SPECTACULAR_SETTINGS = {
    "TITLE": "CSCM API",
    "DESCRIPTION": "多服务器 SSL/TLS 证书集中管理平台",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

# ---- Celery（docs/backend.html：heavy / io / default，结果后端 django-db）----
CELERY_IMPORTS = ("apps.cscm.tasks.jobs",)
CELERY_BROKER_URL = env("CELERY_BROKER_URL", REDIS_URL)
CELERY_RESULT_BACKEND = "django-db"
CELERY_TASK_TRACK_STARTED = True
CELERY_BEAT_SCHEDULER = "django_celery_beat.schedulers:DatabaseScheduler"
CELERY_TASK_TIME_LIMIT = 3600
CELERY_TASK_SOFT_TIME_LIMIT = 3500
CELERY_TASK_DEFAULT_QUEUE = "default"
CELERY_TASK_QUEUES = {"default": {}, "heavy": {}, "io": {}}
CELERY_TASK_ROUTES = {"cscm.tasks.reconcile": {"queue": "default"}}

# ---- 日志（docs/backend.html：trace_id 贯穿；保留期由 system.clean_retention 清理）----
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)
(MEDIA_ROOT).mkdir(exist_ok=True)
LOG_LEVEL = env("LOG_LEVEL", "INFO")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"trace_id": {"()": "apps.common.middleware.TraceIdFilter"},
                "redact": {"()": "apps.common.redactor.RedactingFilter"}},
    "formatters": {"standard": {"format": "%(asctime)s %(levelname)s [%(trace_id)s] %(name)s %(message)s"}},
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "standard", "filters": ["trace_id", "redact"]},
        "file_all": {"class": "logging.handlers.RotatingFileHandler",
                     "filename": str(LOG_DIR / "app.log"), "maxBytes": 10 * 1024 * 1024,
                     "backupCount": 5, "filters": ["trace_id", "redact"], "formatter": "standard", "level": "INFO"},
        "file_error": {"class": "logging.handlers.RotatingFileHandler",
                       "filename": str(LOG_DIR / "error.log"), "maxBytes": 10 * 1024 * 1024,
                       "backupCount": 5, "filters": ["trace_id", "redact"], "formatter": "standard", "level": "ERROR"},
    },
    "root": {"handlers": ["console", "file_all", "file_error"], "level": LOG_LEVEL},
    "loggers": {"django": {"level": LOG_LEVEL}, "apps": {"level": LOG_LEVEL, "propagate": True}},
}

# 凭证加密主密钥（docs/security.html）
CSCM_MASTER_KEY_FILE = env("CSCM_MASTER_KEY_FILE", "var/keys/master.key")
# 登录锁定（database-ops.html 参数）
LOGIN_FAIL_LIMIT = env_int("LOGIN_FAIL_LIMIT", 5)
LOGIN_LOCK_MINUTES = env_int("LOGIN_LOCK_MINUTES", 15)
