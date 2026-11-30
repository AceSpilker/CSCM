"""API v1 路由聚合（docs/api.html）：/api/v1/{auth,system,servers,certificates,tasks,...}。"""
from django.urls import include, path

urlpatterns = [
    path("auth/", include("apps.system.urls_auth")),
    path("system/", include("apps.system.urls")),
    path("", include("apps.cscm.urls")),
]
