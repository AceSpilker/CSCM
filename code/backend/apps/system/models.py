"""系统管理模型（docs/database-ops.html 系统表）：用户 / 角色 / 菜单 / 参数 / 登录与操作日志。

全部继承 BaseModel（六基础字段，id 自增主键 + del_flag 逻辑删除 + 审计四字段）。
"""
from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models

from apps.common.models import BaseModel, SoftDeleteManager


class UserSoftDeleteManager(UserManager, SoftDeleteManager):
    """AbstractUser 自带 objects = UserManager，会覆盖 BaseModel 的软删除管理器，导致已删用户仍出现在列表且可登录。
    按 MRO 组合：create_user / create_superuser 沿用 UserManager，get_queryset 过滤 del_flag。"""

    pass


class User(AbstractUser, BaseModel):
    """sys_user：登录账号。status=False 停用；is_superuser 超级管理员。"""

    objects = UserSoftDeleteManager()

    nickname = models.CharField(max_length=64, blank=True, default="", verbose_name="昵称")
    avatar = models.CharField(max_length=512, blank=True, default="", verbose_name="头像")
    phone = models.CharField(max_length=20, blank=True, default="", verbose_name="手机号")
    last_login_ip = models.CharField(max_length=64, blank=True, default="", verbose_name="最近登录 IP")
    status = models.BooleanField(default=True, verbose_name="状态（True 启用）")
    remark = models.CharField(max_length=255, blank=True, default="", verbose_name="备注")
    roles = models.ManyToManyField("Role", through="UserRole", related_name="users", verbose_name="角色")

    class Meta:
        db_table = "sys_user"
        verbose_name = "用户"


class Role(BaseModel):
    """sys_role：角色。内置五个（super_admin / sys_admin / cert_admin / ops / viewer）。"""

    name = models.CharField(max_length=64, verbose_name="角色名称")
    code = models.CharField(max_length=64, unique=True, verbose_name="角色编码")
    status = models.BooleanField(default=True, verbose_name="状态")
    remark = models.CharField(max_length=255, blank=True, default="", verbose_name="备注")
    menus = models.ManyToManyField("Menu", through="RoleMenu", related_name="roles", verbose_name="菜单权限")

    class Meta:
        db_table = "sys_role"
        verbose_name = "角色"


class Menu(BaseModel):
    """sys_menu：动态菜单树；TYPE_BUTTON 的按钮节点即权限点注册表。"""

    TYPE_DIR, TYPE_MENU, TYPE_BUTTON = "dir", "menu", "button"
    TYPE_CHOICES = [(TYPE_DIR, "目录"), (TYPE_MENU, "菜单"), (TYPE_BUTTON, "按钮")]

    name = models.CharField(max_length=64, verbose_name="路由名（唯一）")
    title = models.CharField(max_length=64, verbose_name="显示名")
    menu_type = models.CharField(max_length=16, choices=TYPE_CHOICES, default=TYPE_MENU, verbose_name="类型")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.CASCADE,
                               related_name="children", db_column="parent_id", verbose_name="上级")
    icon = models.CharField(max_length=255, blank=True, default="", verbose_name="图标")
    path = models.CharField(max_length=255, blank=True, default="", verbose_name="路由路径")
    component = models.CharField(max_length=255, blank=True, default="", verbose_name="组件路径")
    permission = models.CharField(max_length=128, blank=True, default="", verbose_name="权限标识")
    visible = models.BooleanField(default=True, verbose_name="是否显示")
    order_num = models.IntegerField(default=0, verbose_name="排序")

    class Meta:
        db_table = "sys_menu"
        verbose_name = "菜单"
        ordering = ["order_num", "id"]

    def __str__(self):
        return self.title


class UserRole(BaseModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="user_roles", db_column="user_id")
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="user_roles", db_column="role_id")

    class Meta:
        db_table = "sys_user_role"
        unique_together = [("user", "role")]


class RoleMenu(BaseModel):
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="role_menus", db_column="role_id")
    menu = models.ForeignKey(Menu, on_delete=models.CASCADE, related_name="role_menus", db_column="menu_id")

    class Meta:
        db_table = "sys_role_menu"
        unique_together = [("role", "menu")]


class Config(BaseModel):
    """sys_config：运行参数（内置项不可删，改动记操作日志）。"""

    key = models.CharField(max_length=128, unique=True, verbose_name="参数键")
    name = models.CharField(max_length=128, verbose_name="参数名")
    value = models.TextField(blank=True, default="", verbose_name="参数值")
    is_builtin = models.BooleanField(default=False, verbose_name="是否内置")

    class Meta:
        db_table = "sys_config"
        verbose_name = "参数"


class LoginLog(BaseModel):
    """sys_login_log：只追加。"""

    username = models.CharField(max_length=64, verbose_name="登录名")
    ok = models.BooleanField(default=False, verbose_name="是否成功")
    msg_code = models.CharField(max_length=64, blank=True, default="", verbose_name="结果码")
    ip = models.CharField(max_length=64, blank=True, default="", verbose_name="来源 IP")
    user_agent = models.CharField(max_length=255, blank=True, default="", verbose_name="UA")

    class Meta:
        db_table = "sys_login_log"
        verbose_name = "登录日志"
        ordering = ["-id"]


class OperationLog(BaseModel):
    """sys_operation_log：只追加，params 已脱敏。"""

    user_id = models.BigIntegerField(null=True, blank=True, verbose_name="用户")
    username = models.CharField(max_length=64, blank=True, default="", verbose_name="登录名")
    module = models.CharField(max_length=64, blank=True, default="", verbose_name="模块")
    method = models.CharField(max_length=16, verbose_name="方法")
    path = models.CharField(max_length=255, verbose_name="路径")
    params = models.TextField(blank=True, default="", verbose_name="脱敏参数")
    code = models.IntegerField(default=0, verbose_name="HTTP 状态")
    biz_code = models.CharField(max_length=32, blank=True, default="", verbose_name="业务码（统一响应 code；0 / 空为成功）")
    ip = models.CharField(max_length=64, blank=True, default="", verbose_name="来源 IP")
    cost_ms = models.IntegerField(default=0, verbose_name="耗时（毫秒）")
    trace_id = models.CharField(max_length=64, blank=True, default="", verbose_name="链路 ID")

    class Meta:
        db_table = "sys_operation_log"
        verbose_name = "操作日志"
        ordering = ["-id"]
