"""总路由：探针 / 文档 / API v1（docs/api.html）。"""
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView


def healthz(request):
    return JsonResponse({"status": "ok"})


def readyz(request):
    """就绪探针：MySQL / Redis 连通（docs/backend.html 管理命令与探针）。"""
    checks = {}
    try:
        from django.db import connection

        with connection.cursor() as cur:
            cur.execute("SELECT 1")
        checks["mysql"] = "ok"
    except Exception as e:  # noqa: BLE001
        checks["mysql"] = f"fail: {e}"
    try:
        from django.core.cache import cache

        cache.set("cscm:healthz", "1", 5)
        checks["redis"] = "ok"
    except Exception as e:  # noqa: BLE001
        checks["redis"] = f"fail: {e}"
    ok_all = all(v == "ok" for v in checks.values())
    return JsonResponse({"status": "ok" if ok_all else "degraded", "checks": checks},
                        status=200 if ok_all else 503)


urlpatterns = [
    path("healthz", healthz),
    path("readyz", readyz),
    path("admin/", admin.site.urls),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="api-docs"),
    path("api/v1/", include(("config.api_v1", "api_v1"), namespace="api-v1")),
]
