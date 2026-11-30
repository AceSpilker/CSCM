"""表基类：六个基础字段统一维护（docs/database.html 建表规范，所有表无例外）。

create_by / update_by 由调用侧经 fill_audit_user() 从请求用户填充；
del_flag 由 SoftDeleteManager 默认过滤，业务查询天然排除已删数据。
"""
from django.db import models


class SoftDeleteManager(models.Manager):
    """默认排除逻辑删除数据；需要含已删数据时显式用 all_objects。"""

    def get_queryset(self):
        return super().get_queryset().filter(del_flag=False)


class BaseModel(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="主键")
    del_flag = models.BooleanField(default=False, verbose_name="删除标记（0 正常 / 1 已删除）")
    create_by = models.BigIntegerField(null=True, blank=True, verbose_name="创建人（sys_user.id）")
    create_time = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")
    update_by = models.BigIntegerField(null=True, blank=True, verbose_name="更新人")
    update_time = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    objects = SoftDeleteManager()
    all_objects = models.Manager()

    class Meta:
        abstract = True

    def mark_deleted(self, user_id=None):
        """逻辑删除（唯一性改写等由各服务层按 docs/database.html 规则处理）。"""
        self.del_flag = True
        fields = ["del_flag"]
        if user_id is not None:
            self.update_by = user_id
            fields.append("update_by")
        self.save(update_fields=fields + ["update_time"])


def fill_audit_user(instance, user_id):
    """在 create/update 保存前填充 create_by / update_by（幂等）。"""
    if user_id is None:
        return instance
    if instance.pk is None and instance.create_by is None:
        instance.create_by = user_id
    instance.update_by = user_id
    return instance
