"""CSCM 业务模型（docs/database.html 规范与业务表 + database-ops.html 任务 / 监控 / 系统表）。

所有模型继承 BaseModel：id 自增主键 + del_flag 逻辑删除 + create_by / create_time /
update_by / update_time（六基础字段，每表无例外）。业务唯一键保留唯一索引；追加型表
（任务日志 / 部署步骤 / 健康检查 / 通知记录）只追加不更新。凭证字段用 EncryptedTextField
（AES-GCM，AAD 绑定表:字段:主键，docs/security.html）；SecretMixin 必须写在 BaseModel 之前
（MRO：super().save() 需先经过混入再落到 Model.save）。
"""
from django.db import models

from apps.common.crypto import EncryptedTextField, SecretMixin
from apps.common.models import BaseModel

V32 = dict(max_length=32)


class SshCredential(SecretMixin, BaseModel):
    """ssl_ssh_credential：SSH 私钥密文独立成表（docs/database.html）。"""

    SECRET_FIELDS = ("private_key_ciphertext", "passphrase_ciphertext")

    credential_name = models.CharField(max_length=128, unique=True, verbose_name="凭证名称")
    key_type = models.CharField(max_length=32, verbose_name="密钥类型（ed25519 / rsa / ecdsa）")
    private_key_ciphertext = EncryptedTextField(verbose_name="私钥密文（AES-GCM）")
    private_key_version = models.CharField(max_length=16, verbose_name="主密钥版本号")
    public_key_fingerprint = models.CharField(max_length=128, verbose_name="公钥指纹（可展示）")
    passphrase_ciphertext = EncryptedTextField(blank=True, default="", verbose_name="私钥口令密文")
    last_used_time = models.DateTimeField(null=True, blank=True, verbose_name="最近使用时间")
    remark = models.TextField(blank=True, default="", verbose_name="备注")

    class Meta:
        db_table = "ssl_ssh_credential"
        verbose_name = "SSH 凭证"


class Server(BaseModel):
    """ssl_server：业务服务器（docs/database.html ssl_server 表）。"""

    server_name = models.CharField(max_length=128, unique=True, verbose_name="服务器名称")
    host = models.CharField(max_length=255, verbose_name="IP 或主机名")
    ssh_port = models.IntegerField(default=22, verbose_name="SSH 端口")
    ssh_username = models.CharField(max_length=64, verbose_name="部署专用用户")
    credential_id = models.BigIntegerField(verbose_name="SSH 凭证（ssl_ssh_credential.id）")
    host_key_fingerprint = models.CharField(max_length=255, verbose_name="Host Key 指纹（SHA256:…）")
    host_key_type = models.CharField(max_length=32, blank=True, default="", verbose_name="Host Key 类型")
    os_type = models.CharField(max_length=64, blank=True, default="", verbose_name="操作系统")
    nginx_path = models.CharField(max_length=255, blank=True, default="/usr/sbin/nginx", verbose_name="Nginx 路径")
    nginx_reload_method = models.CharField(max_length=32, blank=True, default="signal", verbose_name="重载方式")
    https_port = models.IntegerField(default=443, verbose_name="HTTPS 端口（健康检查探测用；非 443 需在此填写）")
    ssl_base_path = models.CharField(max_length=255, blank=True, default="/etc/nginx/ssl", verbose_name="证书部署根目录")
    status = models.CharField(max_length=32, default="ENABLED", db_index=True, verbose_name="状态")
    ssh_status = models.CharField(max_length=32, blank=True, default="UNKNOWN", verbose_name="SSH 状态")
    nginx_status = models.CharField(max_length=32, blank=True, default="UNKNOWN", verbose_name="Nginx 状态")
    nginx_version = models.CharField(max_length=32, blank=True, default="", verbose_name="Nginx 版本")
    ssh_latency_ms = models.IntegerField(null=True, blank=True, verbose_name="最近连接延迟（ms）")
    disk_used_gb = models.IntegerField(null=True, blank=True, verbose_name="磁盘已用（GB）")
    disk_total_gb = models.IntegerField(null=True, blank=True, verbose_name="磁盘总量（GB）")
    dir_perm_status = models.CharField(max_length=32, blank=True, default="UNKNOWN", verbose_name="证书目录权限状态")
    last_check_time = models.DateTimeField(null=True, blank=True, verbose_name="最近检测时间")
    error_message = models.TextField(blank=True, default="", verbose_name="最近异常原因（Host Key 不符 / 检测失败）")
    remark = models.TextField(blank=True, default="", verbose_name="备注")

    class Meta:
        db_table = "ssl_server"
        verbose_name = "服务器"
        indexes = [models.Index(fields=["credential_id"], name="idx_server_credential_id")]


class DnsProvider(SecretMixin, BaseModel):
    """ssl_dns_provider：DNS 服务商 / Zone（docs/database.html）。"""

    SECRET_FIELDS = ("credential_ciphertext",)

    provider_name = models.CharField(max_length=128, verbose_name="显示名称")
    provider_type = models.CharField(max_length=64, db_index=True, verbose_name="服务商类型")
    strategy = models.CharField(max_length=32, verbose_name="接入策略（certbot_plugin / manual_hook）")
    certbot_plugin = models.CharField(max_length=64, blank=True, default="", verbose_name="Certbot 插件名")
    zone_name = models.CharField(max_length=255, db_index=True, verbose_name="DNS Zone")
    auth_type = models.CharField(max_length=32, verbose_name="凭证类型（token / ak_sk）")
    credential_ciphertext = EncryptedTextField(verbose_name="凭证密文（JSON 结构整体加密）")
    credential_version = models.CharField(max_length=32, verbose_name="主密钥版本")
    credential_status = models.CharField(max_length=32, blank=True, default="UNKNOWN", verbose_name="凭证状态")
    credential_expires_at = models.DateTimeField(null=True, blank=True, verbose_name="凭证有效期（人工录入）")
    credential_rotated_at = models.DateTimeField(null=True, blank=True, verbose_name="最近轮换时间")
    propagation_seconds = models.IntegerField(default=60, verbose_name="TXT 传播等待（秒）")
    api_base_url = models.CharField(max_length=255, blank=True, default="", verbose_name="自定义 API 地址")
    status = models.CharField(max_length=32, default="ENABLED", db_index=True, verbose_name="状态")
    last_check_time = models.DateTimeField(null=True, blank=True, verbose_name="最近凭证测试时间")
    remark = models.TextField(blank=True, default="", verbose_name="备注")

    class Meta:
        db_table = "ssl_dns_provider"
        verbose_name = "DNS 服务商"


class Domain(BaseModel):
    """ssl_domain：域名（docs/database.html）。"""

    domain_name = models.CharField(max_length=255, unique=True, verbose_name="域名（小写 Punycode）")
    server_id = models.BigIntegerField(db_index=True, verbose_name="所属服务器")
    dns_provider_id = models.BigIntegerField(db_index=True, verbose_name="DNS 服务商")
    validation_type = models.CharField(max_length=32, default="dns-01", verbose_name="验证方式（V2.0 固定）")
    record_type = models.CharField(max_length=16, blank=True, default="", verbose_name="解析记录类型")
    record_value = models.CharField(max_length=255, blank=True, default="", verbose_name="解析记录值")
    dns_check_status = models.CharField(max_length=32, blank=True, default="UNKNOWN", verbose_name="解析检测状态")
    last_dns_check_time = models.DateTimeField(null=True, blank=True, verbose_name="最近检测时间")
    status = models.CharField(max_length=32, default="ACTIVE", db_index=True, verbose_name="状态")
    remark = models.TextField(blank=True, default="", verbose_name="备注")

    class Meta:
        db_table = "ssl_domain"
        verbose_name = "域名"


class Certificate(BaseModel):
    """ssl_certificate：证书元数据（私钥在 Certbot 目录，不入库，docs/database.html）。"""

    certificate_name = models.CharField(max_length=128, verbose_name="证书名称")
    lineage_name = models.CharField(max_length=255, unique=True, verbose_name="Certbot --cert-name")
    primary_domain = models.CharField(max_length=255, db_index=True, verbose_name="主域名")
    server_id = models.BigIntegerField(db_index=True, verbose_name="目标服务器")
    acme_environment = models.CharField(max_length=16, verbose_name="ACME 环境（staging / production）")
    issuer = models.CharField(max_length=255, blank=True, default="", verbose_name="颁发机构")
    serial_number = models.CharField(max_length=255, blank=True, default="", db_index=True, verbose_name="序列号")
    fingerprint_sha256 = models.CharField(max_length=64, blank=True, default="", db_index=True, verbose_name="SHA-256 指纹")
    key_type = models.CharField(max_length=32, blank=True, default="", verbose_name="私钥类型")
    signature_algorithm = models.CharField(max_length=64, blank=True, default="", verbose_name="签名算法（x509 解析）")
    not_before = models.DateTimeField(null=True, blank=True, verbose_name="生效时间")
    not_after = models.DateTimeField(null=True, blank=True, db_index=True, verbose_name="到期时间")
    status = models.CharField(max_length=32, default="PENDING", db_index=True, verbose_name="状态")
    expiry_level = models.CharField(max_length=32, blank=True, default="", db_index=True, verbose_name="到期级别（派生）")
    auto_renew = models.BooleanField(default=True, verbose_name="自动续期")
    auto_deploy = models.BooleanField(default=True, verbose_name="自动部署")
    health_check_mode = models.CharField(max_length=32, default="strict", verbose_name="健康检查模式")
    acme_email = models.CharField(max_length=255, blank=True, default="", verbose_name="ACME 账户邮箱")
    deploy_path = models.CharField(max_length=255, blank=True, default="", verbose_name="覆盖部署目录")
    last_renew_time = models.DateTimeField(null=True, blank=True, verbose_name="最近续期时间")
    last_deploy_time = models.DateTimeField(null=True, blank=True, verbose_name="最近部署时间")
    last_verify_time = models.DateTimeField(null=True, blank=True, verbose_name="最近检测时间")
    deployed_version = models.CharField(max_length=64, blank=True, default="", verbose_name="服务器 current 版本")
    deployed_checksum = models.CharField(max_length=128, blank=True, default="", verbose_name="部署校验值")
    error_message = models.TextField(blank=True, default="", verbose_name="最近失败原因")
    remark = models.TextField(blank=True, default="", verbose_name="备注")

    class Meta:
        db_table = "ssl_certificate"
        verbose_name = "证书"


class CertificateDomain(BaseModel):
    """ssl_certificate_domain：证书 ↔ 域名（有效记录中每域名唯一，由服务层加锁校验）。"""

    certificate_id = models.BigIntegerField(db_index=True, verbose_name="证书")
    domain_id = models.BigIntegerField(db_index=True, verbose_name="域名")
    is_primary = models.BooleanField(default=False, verbose_name="是否主域名")

    class Meta:
        db_table = "ssl_certificate_domain"
        verbose_name = "证书域名关联"
        unique_together = [("certificate_id", "domain_id")]


class Deployment(BaseModel):
    """ssl_deployment：部署记录（审计需要，长期保留，docs/database.html）。"""

    deploy_no = models.CharField(max_length=64, unique=True, verbose_name="部署编号 D-yyyyMMdd-NNNN")
    certificate_id = models.BigIntegerField(db_index=True, verbose_name="证书")
    server_id = models.BigIntegerField(db_index=True, verbose_name="目标服务器")
    task_id = models.BigIntegerField(null=True, blank=True, db_index=True, verbose_name="关联任务")
    release_version = models.CharField(max_length=64, verbose_name="版本目录名 yyyyMMddHHmmss")
    prev_version = models.CharField(max_length=64, blank=True, default="", verbose_name="部署前版本（回滚目标）")
    checksum_sha256 = models.CharField(max_length=128, verbose_name="fullchain+privkey 合并 SHA-256")
    deploy_status = models.CharField(max_length=32, default="PENDING", db_index=True, verbose_name="部署状态")
    nginx_check_status = models.CharField(max_length=32, blank=True, default="PENDING", verbose_name="Nginx 检查")
    health_check_status = models.CharField(max_length=32, blank=True, default="PENDING", verbose_name="健康检查")
    current_step = models.CharField(max_length=64, blank=True, default="", verbose_name="执行到的步骤")
    error_message = models.TextField(blank=True, default="", verbose_name="失败原因")
    trigger_type = models.CharField(max_length=32, blank=True, default="", verbose_name="触发方式")
    deploy_time = models.DateTimeField(null=True, blank=True, verbose_name="部署完成时间")
    rollback_time = models.DateTimeField(null=True, blank=True, verbose_name="回滚时间")
    rollback_task_id = models.BigIntegerField(null=True, blank=True, verbose_name="回滚任务")

    class Meta:
        db_table = "ssl_deployment"
        verbose_name = "部署记录"
        ordering = ["-id"]


class DeploymentStep(BaseModel):
    """ssl_deployment_step：逐步骤输出（只追加）。"""

    deployment_id = models.BigIntegerField(db_index=True, verbose_name="部署记录")
    step_no = models.IntegerField(verbose_name="步骤序号")
    step_code = models.CharField(max_length=64, verbose_name="步骤编码（CONNECT / UPLOAD …）")
    step_status = models.CharField(max_length=32, default="PENDING", verbose_name="步骤状态")
    output = models.TextField(blank=True, default="", verbose_name="远程命令输出（已脱敏 ≤16KB）")
    started_at = models.DateTimeField(null=True, blank=True, verbose_name="开始时间")
    finished_at = models.DateTimeField(null=True, blank=True, verbose_name="结束时间")
    duration_ms = models.IntegerField(null=True, blank=True, verbose_name="耗时（ms）")

    class Meta:
        db_table = "ssl_deployment_step"
        verbose_name = "部署步骤"
        unique_together = [("deployment_id", "step_no")]


class SslTask(BaseModel):
    """ssl_task：异步任务唯一真相源（docs/database-ops.html + backend.html 任务清单）。"""

    task_no = models.CharField(max_length=64, unique=True, verbose_name="任务编号 T-yyyyMMdd-NNNN")
    task_type = models.CharField(max_length=32, db_index=True, verbose_name="任务类型")
    task_name = models.CharField(max_length=255, verbose_name="展示名称")
    certificate_id = models.BigIntegerField(null=True, blank=True, verbose_name="关联证书")
    server_id = models.BigIntegerField(null=True, blank=True, verbose_name="关联服务器")
    domain_id = models.BigIntegerField(null=True, blank=True, verbose_name="关联域名")
    deployment_id = models.BigIntegerField(null=True, blank=True, verbose_name="关联部署")
    task_status = models.CharField(max_length=32, default="PENDING", db_index=True,
                                   verbose_name="状态（PENDING…SUCCESS/FAILED…）")
    queue = models.CharField(max_length=32, default="default",
                             verbose_name="队列（heavy / io / default）")
    celery_task_id = models.CharField(max_length=128, blank=True, default="", db_index=True, verbose_name="Celery ID")
    trigger_type = models.CharField(max_length=32, blank=True, default="", verbose_name="触发方式")
    triggered_by_id = models.BigIntegerField(null=True, blank=True, verbose_name="触发人")
    triggered_by_name = models.CharField(max_length=64, blank=True, default="", verbose_name="触发人名称（系统任务为空）")
    params = models.JSONField(null=True, blank=True, verbose_name="参数快照（已脱敏）")
    retry_count = models.IntegerField(default=0, verbose_name="已重试次数")
    max_retry = models.IntegerField(default=3, verbose_name="重试上限")
    retry_of_id = models.BigIntegerField(null=True, blank=True, verbose_name="人工重试来源任务（原任务保留）")
    next_retry_at = models.DateTimeField(null=True, blank=True, verbose_name="下次重试时间")
    progress = models.IntegerField(default=0, verbose_name="进度 0-100")
    current_step = models.CharField(max_length=64, blank=True, default="", verbose_name="当前步骤")
    start_time = models.DateTimeField(null=True, blank=True, verbose_name="开始时间")
    end_time = models.DateTimeField(null=True, blank=True, verbose_name="结束时间")
    duration_ms = models.IntegerField(null=True, blank=True, verbose_name="耗时（ms）")
    result_summary = models.TextField(blank=True, default="", verbose_name="结果摘要")
    error_code = models.CharField(max_length=64, blank=True, default="", verbose_name="错误分类码")
    error_message = models.TextField(blank=True, default="", verbose_name="失败原因")

    class Meta:
        db_table = "ssl_task"
        verbose_name = "异步任务"
        ordering = ["-id"]
        indexes = [
            models.Index(fields=["task_status", "create_time"], name="idx_task_status_time"),
            models.Index(fields=["certificate_id", "create_time"], name="idx_task_cert_time"),
            models.Index(fields=["task_type", "task_status"], name="idx_task_type_status"),
        ]


class TaskLog(BaseModel):
    """ssl_task_log：任务日志（只追加；终态后由 Redis 缓存批量落库）。"""

    task_id = models.BigIntegerField(db_index=True, verbose_name="任务")
    seq = models.IntegerField(verbose_name="任务内自增序号")
    level = models.CharField(max_length=16, default="INFO", verbose_name="级别")
    step = models.CharField(max_length=64, blank=True, default="", verbose_name="所属步骤")
    message = models.TextField(verbose_name="日志内容（已脱敏 ≤8KB）")
    log_time = models.DateTimeField(verbose_name="记录时间（毫秒精度）")

    class Meta:
        db_table = "ssl_task_log"
        verbose_name = "任务日志"
        unique_together = [("task_id", "seq")]


class Alert(BaseModel):
    """ssl_alert：告警（去重键 类型:对象类型:对象ID，docs/database-ops.html）。"""

    alert_no = models.CharField(max_length=64, unique=True, verbose_name="告警编号 A-yyyyMMdd-NNNN")
    alert_type = models.CharField(max_length=64, db_index=True, verbose_name="告警类型")
    level = models.CharField(max_length=16, db_index=True, verbose_name="级别（INFO / WARN / CRITICAL）")
    title = models.CharField(max_length=255, verbose_name="标题")
    content = models.TextField(verbose_name="正文")
    object_type = models.CharField(max_length=32, verbose_name="对象类型")
    object_id = models.BigIntegerField(verbose_name="对象 ID")
    dedupe_key = models.CharField(max_length=191, db_index=True, verbose_name="去重键")
    status = models.CharField(max_length=32, default="OPEN", db_index=True, verbose_name="状态")
    repeat_count = models.IntegerField(default=1, verbose_name="重复次数")
    first_seen_at = models.DateTimeField(verbose_name="首次发生")
    last_seen_at = models.DateTimeField(verbose_name="最近发生")
    silenced_until = models.DateTimeField(null=True, blank=True, verbose_name="静默至（静默期内不重复通知）")
    acked_by = models.CharField(max_length=64, blank=True, default="", verbose_name="确认人")
    acked_at = models.DateTimeField(null=True, blank=True, verbose_name="确认时间")
    resolved_at = models.DateTimeField(null=True, blank=True, verbose_name="恢复时间")
    channels_json = models.JSONField(null=True, blank=True, verbose_name="已推送渠道")

    class Meta:
        db_table = "ssl_alert"
        verbose_name = "告警"
        ordering = ["-id"]
        indexes = [models.Index(fields=["object_type", "object_id"], name="idx_alert_object")]


class HealthCheck(BaseModel):
    """ssl_health_check：健康检查记录（只追加，按保留期清理）。"""

    certificate_id = models.BigIntegerField(db_index=True, verbose_name="证书")
    server_id = models.BigIntegerField(null=True, blank=True, verbose_name="服务器")
    task_id = models.BigIntegerField(null=True, blank=True, verbose_name="任务")
    domain_name = models.CharField(max_length=255, verbose_name="被检测域名")
    check_type = models.CharField(max_length=32, verbose_name="检测类型（https / cert_verify）")
    http_status = models.IntegerField(null=True, blank=True, verbose_name="HTTP 状态码")
    handshake_ms = models.IntegerField(null=True, blank=True, verbose_name="握手耗时（ms）")
    tls_ok = models.BooleanField(null=True, verbose_name="握手是否成功")
    chain_valid = models.BooleanField(null=True, verbose_name="证书链是否完整")
    fingerprint_match = models.BooleanField(null=True, verbose_name="指纹是否与中央库一致")
    served_fingerprint = models.CharField(max_length=64, blank=True, default="", verbose_name="线上证书指纹")
    result = models.CharField(max_length=16, verbose_name="结果（PASS / WARN / FAIL）")
    error_message = models.TextField(blank=True, default="", verbose_name="失败原因")
    check_time = models.DateTimeField(verbose_name="检测时间")

    class Meta:
        db_table = "ssl_health_check"
        verbose_name = "健康检查"
        indexes = [models.Index(fields=["result", "check_time"], name="idx_health_result_time")]


class NotificationChannel(SecretMixin, BaseModel):
    """ssl_notification_channel：通知渠道（docs/database-ops.html）。"""

    SECRET_FIELDS = ("config_ciphertext",)

    channel_name = models.CharField(max_length=128, verbose_name="渠道名称")
    channel_type = models.CharField(max_length=32, verbose_name="类型（EMAIL / WECOM / DINGTALK / TELEGRAM / INAPP）")
    config_ciphertext = EncryptedTextField(verbose_name="配置密文（SMTP / Webhook / Bot Token 整体加密）")
    config_version = models.CharField(max_length=32, verbose_name="主密钥版本")
    recipients_masked = models.CharField(max_length=255, blank=True, default="", verbose_name="接收人摘要（脱敏）")
    min_level = models.CharField(max_length=16, default="INFO", verbose_name="最低通知级别")
    enabled = models.BooleanField(default=True, verbose_name="是否启用")
    last_sent_at = models.DateTimeField(null=True, blank=True, verbose_name="最近发送时间")
    last_result = models.CharField(max_length=16, blank=True, default="", verbose_name="最近发送结果")
    remark = models.TextField(blank=True, default="", verbose_name="备注")

    class Meta:
        db_table = "ssl_notification_channel"
        verbose_name = "通知渠道"


class NotificationLog(BaseModel):
    """ssl_notification_log：发送记录（只追加，按保留期清理）。"""

    channel_id = models.BigIntegerField(db_index=True, verbose_name="渠道")
    alert_id = models.BigIntegerField(null=True, blank=True, db_index=True, verbose_name="告警（测试发送为空）")
    subject = models.CharField(max_length=255, verbose_name="主题")
    status = models.CharField(max_length=16, verbose_name="结果（SUCCESS / FAILED）")
    error_message = models.TextField(blank=True, default="", verbose_name="失败原因")
    sent_at = models.DateTimeField(db_index=True, verbose_name="发送时间")

    class Meta:
        db_table = "ssl_notification_log"
        verbose_name = "通知记录"
        ordering = ["-id"]
