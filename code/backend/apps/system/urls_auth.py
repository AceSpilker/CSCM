"""认证路由（docs/api.html）：/api/v1/auth/..."""
from django.urls import path

from apps.system import views

urlpatterns = [
    path("captcha/", views.captcha),
    path("login/", views.login),
    path("refresh/", views.refresh),
    path("logout/", views.logout),
    path("me/", views.me),
    path("password/", views.change_password),
    path("profile/", views.profile),
]
