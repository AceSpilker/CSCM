"""系统管理路由：/api/v1/system/{users,roles,menus,configs}（docs/api.html）。"""
from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.system import views

router = DefaultRouter(trailing_slash=True)
router.register("users", views.UserViewSet, basename="system-user")
router.register("roles", views.RoleViewSet, basename="system-role")
router.register("menus", views.MenuViewSet, basename="system-menu")
router.register("configs", views.ConfigViewSet, basename="system-config")

urlpatterns = router.urls + [
    path("status", views.system_status),
    # 定时任务 / 操作日志等框架增强接口在后续阶段按需补充
]
