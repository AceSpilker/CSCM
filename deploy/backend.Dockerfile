# CSCM backend（docs/deployment.html 中央服务器组件）
# 构建：docker build --platform linux/amd64 -f deploy/backend.Dockerfile -t cscm-backend:latest code/backend
FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_INDEX_URL=https://mirrors.aliyun.com/pypi/simple/ \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    TZ=Asia/Shanghai \
    DJANGO_SETTINGS_MODULE=config.settings.prod

# 运行用户（数据卷属主，docs：权限 0700）
RUN groupadd -g 1000 cscm && useradd -u 1000 -g cscm -m -s /usr/sbin/nologin cscm

WORKDIR /app

# 依赖层（独立层缓存）
COPY requirements/base.txt requirements/base.txt
RUN pip install -r requirements/base.txt pymysql gunicorn

# Certbot 独立 venv（worker-heavy 用；含 Cloudflare 插件，docs/workflows DNS-01 策略 A）
RUN python -m venv /opt/certbot && /opt/certbot/bin/pip install certbot certbot-dns-cloudflare && /opt/certbot/bin/pip cache purge

COPY apps apps
COPY config config
COPY manage.py manage.py

# 数据卷挂载点
RUN mkdir -p /etc/cscm/keys /var/lib/cscm/letsencrypt /var/lib/cscm/backup && chown -R cscm:cscm /app /etc/cscm /var/lib/cscm
USER cscm

EXPOSE 8000
# gunicorn 启动由 compose 提供；默认命令仅为占位
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--threads", "2", "--timeout", "120", "--access-logfile", "-"]
