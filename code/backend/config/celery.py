"""Celery 应用（docs/backend.html）：队列 heavy / io / default，Beat 计划存 MySQL。"""
import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("cscm")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
