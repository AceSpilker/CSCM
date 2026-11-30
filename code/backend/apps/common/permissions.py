"""RBAC 权限校验（docs：权限串三段式 app:resource:action，菜单按钮即权限点注册表）。

ViewSet 声明 rbac_permissions = {"list": "resource:server:view", "create": "resource:server:create", ...}；
用户权限集合 = 其角色绑定的全部菜单 / 按钮的 permission 非空集合，超级管理员直接放行。
"""
from rest_framework.permissions import BasePermission

from apps.common.exceptions import BizError


def user_permissions(user) -> set[str]:
    if not user or not user.is_authenticated:
        return set()
    if getattr(user, "_perm_cache", None) is None:
        from apps.system.models import Menu

        user._perm_cache = set(
            Menu.objects.filter(roles__users=user, roles__status=True, roles__del_flag=False)
            .exclude(permission="").values_list("permission", flat=True).distinct())
    return user._perm_cache


class RbacPermission(BasePermission):
    message = "无权限执行该操作"

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.is_superuser:
            return True
        perm_map = getattr(view, "rbac_permissions", None)
        if not perm_map:
            return True                             # 未声明的视图不拦截（框架页自行控制）
        perm = perm_map.get(view.action) if hasattr(view, "action") else None
        if perm is None:
            raise BizError(403, "AUTH.PERMISSION_DENIED", f"动作 {getattr(view, 'action', '?')} 未配置权限串")
        return perm in user_permissions(user)
