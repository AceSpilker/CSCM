"""种子数据（docs/modules.html 菜单与权限 · database-ops.html 参数 · backend.html 任务清单）。

幂等。内容：
- 内置角色五个：super_admin / sys_admin / cert_admin / ops / viewer；
- 菜单：仪表盘 + 资源 / 证书 / 自动化 / 监控 / 日志 / 系统 六目录 + 通知配置（/notify/channel），
  按钮节点即权限点注册表（权限管理页按模块分组展示，docs/modules.html）；
- sys_config：框架基础参数 + CSCM 业务参数；
- Beat 计划：CSCM 九条内置计划（backend.html 任务清单）；
- 种子账号 admin（初始密码 = sys.user.initPassword，首次登录后修改）。
"""
import random

from django.core.management.base import BaseCommand
from django_celery_beat.models import CrontabSchedule, PeriodicTask

from apps.cscm.models import SslTask
from apps.system.models import Config, Menu, Role, User, UserRole

# 图标用原型线性图标名（frontend/src/assets/icons.svg 雪碧图，与 prototype P.MENU 一一对应）
ICON = {
    "dashboard": "dashboard", "resource": "server", "server": "server", "domain": "globe",
    "provider": "cloud", "cert": "shield", "cert-list": "shield", "apply": "award",
    "deploy": "layers", "ops": "list-checks", "task": "list-checks", "renew": "refresh",
    "schedule": "calendar", "failed": "alert-triangle", "monitor": "activity", "expiry": "clock",
    "server-mon": "activity", "https": "gauge", "alert": "bell", "log": "file-text",
    "op-log": "file-text", "login-log": "key", "task-log": "terminal", "deploy-log": "layers",
    "system": "settings", "user": "users", "role": "id-card", "menu": "sitemap", "config": "settings",
    "notify": "message",
}


class Command(BaseCommand):
    help = "初始化 CSCM 种子数据（幂等）"

    def handle(self, *args, **options):
        roles = {}
        for code, name, desc in [
            ("super_admin", "超级管理员", "全部权限，不可编辑"),
            ("sys_admin", "系统管理员", "系统管理、用户与日志"),
            ("cert_admin", "证书管理员", "证书申请 / 续期 / 归档与监控"),
            ("ops", "运维人员", "服务器资源、部署执行与任务重试"),
            ("viewer", "普通查看用户", "各模块只读"),
        ]:
            roles[code], _ = Role.objects.get_or_create(code=code, defaults={"name": name, "status": True, "remark": desc})

        # ---------------------------------------------------------------- 菜单
        def menu(parent, name, title, mtype="menu", icon="", path="", component="",
                 permission="", visible=True, order=1):
            obj, created = Menu.all_objects.get_or_create(
                name=name, defaults=dict(title=title, menu_type=mtype, icon=ICON.get(icon, icon),
                                         path=path, component=component, permission=permission,
                                         visible=visible, order_num=order, parent=parent))
            if not created and obj.title != title:
                obj.title = title
                obj.save(update_fields=["title"])
            if not created and (obj.path != path or obj.visible != visible or obj.order_num != order
                                or obj.parent_id != (parent.id if parent else None)):
                # 种子结构变更（失败任务改为可见、通知配置归入系统管理）同步到已有库
                obj.path, obj.visible, obj.parent_id, obj.order_num = path, visible, (parent.id if parent else None), order
                obj.save(update_fields=["path", "visible", "parent", "order_num"])
            if not created and obj.icon != ICON.get(icon, icon) and obj.icon[:1].isupper():
                # 早期种子写的是 Element Plus 图标名（PascalCase），一次性迁移为原型图标名
                obj.icon = ICON.get(icon, icon)
                obj.save(update_fields=["icon"])
            return obj

        def page(parent, name, title, icon, path, component, permission="", visible=True, order=1):
            return menu(parent, name, title, "menu", icon, path, component, permission, visible, order)

        def button(parent, name, title, permission, order=1):
            return menu(parent, name, title, "button", "", "", "", permission, True, order)

        # 顶级：仪表盘（首页，登录即可用 → 授予全部角色）
        m_dash = page(None, "Dashboard", "仪表盘", "dashboard", "/dashboard", "dashboard/index",
                      permission="dashboard:overview:view", order=1)
        page(None, "UserCenter", "个人中心", "user", "/user-center", "system/user-center/index",
             visible=False, order=99)

        # 资源管理
        m_res = menu(None, "Resource", "资源管理", "dir", "resource", "/resource", order=10)
        m_server = page(m_res, "Server", "服务器管理", "server", "servers", "resource/servers/index",
                        "resource:server:view", order=1)
        for nm, act in [("新增", "create"), ("修改", "update"), ("删除", "delete"),
                        ("测试连接", "test"), ("检测", "check")]:
            button(m_server, f"Server{act.capitalize()}", nm, f"resource:server:{act}")
        page(m_res, "ServerDetail", "服务器详情", "server", "servers/:id",
             "resource/servers/detail/index", "resource:server:view", visible=False, order=2)
        m_domain = page(m_res, "Domain", "域名管理", "domain", "domains", "resource/domains/index",
                        "resource:domain:view", order=3)
        for nm, act in [("新增", "create"), ("修改", "update"), ("删除", "delete"), ("检测解析", "check")]:
            button(m_domain, f"Domain{act.capitalize()}", nm, f"resource:domain:{act}")
        m_prov = page(m_res, "DnsProvider", "DNS 服务商", "provider", "dns-providers",
                      "resource/dns-providers/index", "resource:dnsProvider:view", order=4)
        for nm, act in [("新增", "create"), ("修改", "update"), ("删除", "delete"),
                        ("测试凭证", "test"), ("轮换凭证", "rotate")]:
            button(m_prov, f"DnsProvider{act.capitalize()}", nm, f"resource:dnsProvider:{act}")

        # 证书管理
        m_cert = menu(None, "Cert", "证书管理", "dir", "cert", "/cert", order=20)
        m_certs = page(m_cert, "Certificate", "证书列表", "cert-list", "certificates",
                       "cert/certificates/index", "cert:certificate:view", order=1)
        for nm, act in [("修改", "update"), ("部署", "deploy"), ("续期", "renew"),
                        ("检测", "check"), ("归档", "archive")]:
            button(m_certs, f"Certificate{act.capitalize()}", nm, f"cert:certificate:{act}")
        page(m_cert, "CertificateApply", "证书申请", "apply", "certificates/apply", "cert/certificates/apply/index",
             "cert:certificate:issue", order=2)
        page(m_cert, "CertificateDetail", "证书详情", "cert-list", "certificates/:id",
             "cert/certificates/detail/index", "cert:certificate:view", visible=False, order=3)
        m_dep = page(m_cert, "Deployment", "部署记录", "deploy", "deployments",
                     "cert/deployments/index", "cert:deployment:view", order=4)
        button(m_dep, "DeploymentRollback", "回滚", "cert:deployment:rollback")
        button(m_dep, "DeploymentLog", "查看日志", "cert:deployment:view", order=2)

        # 自动化管理
        m_ops = menu(None, "Ops", "自动化管理", "dir", "ops", "/ops", order=30)
        m_task = page(m_ops, "Task", "任务管理", "task", "tasks", "ops/tasks/index",
                      "ops:task:view", order=1)
        button(m_task, "TaskRetry", "重试", "ops:task:retry")
        button(m_task, "TaskCancel", "取消", "ops:task:cancel", order=2)
        page(m_ops, "TaskDetail", "任务详情", "task", "tasks/:id", "ops/tasks/detail/index",
             "ops:task:view", visible=False, order=2)
        # docs/modules.html 路由表：/ops/tasks?status=FAILED（列表预置筛选）；菜单可见并带未解决数徽标
        page(m_ops, "OpsFailedTask", "失败任务", "failed", "tasks/failed", "ops/tasks/index",
             "ops:task:view", order=6)
        page(m_ops, "Renewal", "自动续期配置", "renew", "renewal", "ops/renewal/index",
             "monitor:task:manage", order=4)
        page(m_ops, "Schedule", "定时任务", "schedule", "schedules", "ops/schedules/index",
             "monitor:task:manage", order=5)

        # 监控告警
        m_mon = menu(None, "CscmMonitor", "监控告警", "dir", "monitor", "/monitor", order=40)
        page(m_mon, "MonitorExpiry", "证书到期监控", "expiry", "expiry", "monitor/expiry/index",
             "monitor:alert:view", order=1)
        page(m_mon, "MonitorServers", "服务器状态监控", "server-mon", "servers",
             "monitor/servers/index", "resource:server:view", order=2)
        page(m_mon, "MonitorHttps", "HTTPS 健康检查", "https", "https", "monitor/https/index",
             "monitor:alert:view", order=3)
        m_alert = page(m_mon, "MonitorAlert", "告警记录", "alert", "alerts", "monitor/alerts/index",
                       "monitor:alert:view", order=4)
        button(m_alert, "MonitorAlertAck", "确认 / 关闭", "monitor:alert:ack")
        button(m_alert, "MonitorAlertSilence", "静默", "monitor:alert:silence", order=2)

        # 日志管理
        m_log = menu(None, "CscmLog", "日志管理", "dir", "log", "/log", order=50)
        page(m_log, "OperationLog", "系统操作日志", "op-log", "operations", "log/operations/index",
             "log:operation:view", order=1)
        page(m_log, "LoginLog", "登录日志", "login-log", "login", "log/login/index",
             "log:operation:view", order=2)
        m_tasklog = page(m_log, "TaskLog", "任务执行日志", "task-log", "tasks", "log/tasks/index",
                        "log:task:view", order=3)
        button(m_tasklog, "LogTaskClean", "清理日志", "log:task:clean")
        page(m_log, "LogDeployment", "部署日志", "deploy-log", "deployments", "log/deployments/index",
             "log:deployment:view", order=4)

        # 系统管理
        m_sys = menu(None, "System", "系统管理", "dir", "system", "/system", order=60)
        for res, title, icon, path, order, acts in [
            ("User", "用户管理", "user", "user", 10, ["create", "update", "delete", "resetPwd"]),
            ("Role", "角色管理", "role", "role", 20, ["create", "update", "delete"]),
            ("Menu", "权限管理", "menu", "menu", 30, ["create", "update", "delete"]),
            ("Config", "系统配置", "config", "config", 40, ["update"]),
        ]:
            p = page(m_sys, f"System{res}", title, icon, path, f"system/{res.lower()}/index",
                     f"system:{res.lower()}:list", order=order)
            for idx, act in enumerate(acts):
                button(p, f"System{res}{act}", {"create": "新增", "update": "修改", "delete": "删除",
                                                "resetPwd": "重置密码"}[act], f"system:{res.lower()}:{act}", order=idx + 1)

        # 通知配置（/notify/channel，docs/modules.html 路由表）
        # 通知配置：菜单归入「系统管理」分组（docs 路由 /notify/channel 保持不变）
        m_notify = page(m_sys, "NotifyChannel", "通知配置", "notify", "/notify/channel",
                        "notify/channel/index", "notify:channel:manage", order=50)
        button(m_notify, "NotifyChannelTest", "测试发送", "notify:channel:test")

        # --------------------------------------------------------------- 授权
        # 页面即权限：菜单节点的 permission 即该页的访问权限串，因此「只读角色」绝不能勾选带写权限的页面
        # （证书申请 = cert:certificate:issue、续期 / 定时 = monitor:task:manage、系统管理 = system:*:list）。
        VIEW_PAGES = ["Dashboard", "UserCenter", "Server", "ServerDetail", "Domain", "DnsProvider", "Certificate",
                      "CertificateDetail", "Deployment", "Task", "TaskDetail", "OpsFailedTask",
                      "MonitorExpiry", "MonitorServers", "MonitorHttps", "MonitorAlert",
                      "OperationLog", "LoginLog", "TaskLog", "LogDeployment"]
        SYS_PAGES = ["CertificateApply", "Renewal", "Schedule", "SystemUser", "SystemRole", "SystemMenu", "SystemConfig", "NotifyChannel"]
        ROLE_PAGES = {
            "sys_admin": VIEW_PAGES + SYS_PAGES,
            "cert_admin": VIEW_PAGES + ["CertificateApply"],
            "ops": VIEW_PAGES + ["Renewal", "Schedule"],
            "viewer": VIEW_PAGES,
        }
        DIRS = ["Resource", "Cert", "Ops", "CscmMonitor", "CscmLog", "System"]
        by_name = {m.name: m for m in Menu.all_objects.all()}
        roles["super_admin"].menus.set(Menu.all_objects.values_list("id", flat=True))
        for code, pages in ROLE_PAGES.items():
            roles[code].menus.set([by_name[n].id for n in pages + DIRS if n in by_name])
        # 按钮级授权（角色矩阵，docs/modules.html 权限管理）；同样按同步方式写入，重复执行结果一致
        def grant(code, *names):
            role = roles[code]
            ids = set(role.menus.values_list("id", flat=True))
            ids.update(by_name[n].id for n in names if n in by_name)
            role.menus.set(ids)

        for act in ("Create", "Update", "Delete", "Test", "Check"):
            grant("ops", f"Server{act}", f"Domain{act}")
        grant("ops", "DeploymentRollback", "DeploymentLog", "TaskRetry", "TaskCancel")
        for act in ("Create", "Update", "Delete", "Test", "Rotate"):
            grant("sys_admin", f"DnsProvider{act}")
        grant("sys_admin", "NotifyChannelTest", "LogTaskClean")
        for res in ("User", "Role", "Menu", "Config"):
            for act in ("Create", "Update", "Delete", "ResetPwd"):
                grant("sys_admin", f"System{res}{act}")
        for code in ("sys_admin", "cert_admin", "ops"):
            grant(code, "MonitorAlertAck", "MonitorAlertSilence")
        for act in ("Update", "Deploy", "Renew", "Check", "Archive"):
            grant("cert_admin", f"Certificate{act}")
        grant("cert_admin", "TaskRetry", "TaskCancel")

        # ------------------------------------------------------------ 管理员
        init_pwd = "Basic@2026"
        if not User.all_objects.filter(username="admin").exists():
            User.objects.create_superuser(username="admin", nickname="超级管理员",
                                          password=init_pwd, email="admin@cscm.local")
        admin_user = User.all_objects.get(username="admin")
        UserRole.objects.get_or_create(user=admin_user, role=roles["super_admin"])

        # ------------------------------------------------------------- 参数
        for key, name, value in [
            ("sys.user.initPassword", "用户初始密码", "Basic@2026"),
            ("sys.login.captchaEnabled", "登录验证码开关", "true"),
            ("sys.login.failLimit", "连续失败锁定次数", "5"),
            ("password.min_length", "密码最小长度", "8"),
            ("cert.acme.environment", "默认 ACME 环境（staging / production）", "staging"),
            ("cert.acme.production_authorized", "Production 签发授权（docs §22.3：true 后允许生产签发，仍需提交时二次确认）", "false"),
            ("cert.acme.email", "ACME 账户邮箱", ""),
            ("cert.acme.key_type", "证书私钥类型", "ecdsa"),
            ("cert.acme.propagation_seconds", "DNS 传播等待（秒）", "60"),
            ("cert.renew.enabled", "全局自动续期", "true"),
            ("cert.renew.max_retry", "续期最大自动重试", "3"),
            ("cert.renew.backoff_minutes", "重试退避（分钟，逗号分隔）", "5,15,60"),
            ("cert.renew.fail_alert_threshold", "连续失败告警阈值", "3"),
            ("cert.deploy.max_concurrent", "并发部署任务上限", "3"),
            ("cert.deploy.per_server", "单服务器并发部署上限", "1"),
            ("cert.deploy.health_retries", "健康检查重试次数", "5"),
            ("cert.deploy.health_interval", "健康检查间隔（秒）", "3"),
            ("cert.deploy.auto_rollback", "检查失败自动回滚", "true"),
            ("cert.deploy.hook_path", "Deploy Hook 脚本路径", "/opt/cscm/hooks/deploy-hook.sh"),
            ("cert.expiry.levels", "到期预警阈值（天）", "30,15,7,1"),
            ("ssh.connect_timeout", "SSH 连接超时（秒）", "10"),
            ("ssh.command_timeout", "SSH 命令超时（秒）", "60"),
            ("ssh.host_key_policy", "Host Key 策略（界面不提供改宽选项）", "strict"),
            ("alert.silence.critical_minutes", "严重告警静默（分钟）", "60"),
            ("alert.silence.warn_minutes", "警告告警静默（分钟）", "240"),
            ("security.allow_cidrs", "出站连接放行网段（CIDR，逗号分隔；内网 / 回环默认拒绝，开发环境放行私有网段）",
             "127.0.0.0/8,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16"),
            ("notify.routing.critical", "严重告警路由渠道（逗号分隔类型）", "INAPP,WECOM,EMAIL"),
            ("notify.routing.warn", "警告告警路由渠道（逗号分隔类型）", "INAPP,WECOM"),
            ("notify.routing.info", "提示告警路由渠道（逗号分隔类型）", "INAPP"),
            ("security.mask_secret_chars", "凭证回显末几位", "4"),
            ("storage.certbot_config_dir", "Certbot 配置目录", "/var/lib/cscm/letsencrypt"),
            ("storage.certbot_work_dir", "Certbot 工作目录", "/var/lib/cscm/letsencrypt-work"),
            ("storage.certbot_logs_dir", "Certbot 日志目录", "/var/log/cscm/letsencrypt"),
            ("storage.keep_releases", "服务器保留证书版本数", "5"),
            ("retention.task_log_days", "任务日志保留（天）", "90"),
            ("retention.health_check_days", "健康检查记录保留（天）", "30"),
            ("retention.alert_days", "已恢复告警保留（天）", "180"),
            ("retention.notification_log_days", "通知记录保留（天）", "90"),
            ("retention.finished_task_days", "成功 / 跳过任务保留（天）", "180"),
        ]:
            cfg, created = Config.objects.get_or_create(key=key, defaults={"name": name, "value": value, "is_builtin": True})
            if not created and key == "security.allow_cidrs" and not cfg.value:
                # 放行网段为空 = 拒绝全部内网目标，会让内网部署的健康检查 / 指纹获取全部失败；未设置时补默认值
                cfg.value = value
                cfg.save(update_fields=["value", "update_time"])

        # ------------------------------------------------------- Beat 内置计划
        def schedule(name, task, cron, desc):
            minute, hour, dom, mon, dow = cron.split()
            cr, _ = CrontabSchedule.objects.get_or_create(
                minute=minute, hour=hour, day_of_week=dow, day_of_month=dom,
                month_of_year=mon, timezone="Asia/Shanghai")
            PeriodicTask.objects.update_or_create(
                name=name, defaults={"task": task, "crontab": cr, "enabled": True, "description": desc})

        schedule("certbot 续期检查", "cscm.tasks.certbot.renew_all", "17 3,15 * * *",
                 "每日 03:17 / 15:17 整轮 certbot renew + Deploy Hook（分钟随机避免整点拥堵）")
        schedule("证书到期扫描", "cscm.tasks.monitoring.scan_expiry", "0 2 * * *",
                 "每日 02:00 重算 expiry_level，产生 / 关闭告警")
        schedule("服务器连接检测", "cscm.tasks.servers.check_all", "*/5 * * * *",
                 "每 5 分钟检测 SSH / Nginx / 磁盘 / 目录权限")
        schedule("HTTPS 健康检查", "cscm.tasks.monitoring.check_https", "*/10 * * * *",
                 "每 10 分钟对已部署证书做 TLS 握手与指纹比对")
        schedule("证书有效性检测", "cscm.tasks.certificates.verify_all", "15 2 * * *",
                 "每日 02:15 全量解析证书链与指纹")
        schedule("DNS 解析检测", "cscm.tasks.monitoring.check_dns", "30 2 * * *",
                 "每日 02:30 全量域名解析与 DNS 凭证检测")
        schedule("离线补偿部署", "cscm.tasks.deployments.compensate", "*/30 * * * *",
                 "每 30 分钟为「中央已续期、服务器未更新且在线」的证书创建部署任务")
        schedule("保留期清理", "cscm.tasks.system.clean_retention", "0 4 * * 0",
                 "每周日 04:00 按保留期清理任务日志 / 健康检查 / 已恢复告警")
        schedule("任务补偿重投", "cscm.tasks.reconcile", "*/5 * * * *",
                 "每 5 分钟重投 QUEUED 超 3 分钟且无 Worker 心跳的任务（共享 Redis allkeys-lru 兜底）")
        schedule("每日备份", "cscm.tasks.system.backup", "30 1 * * *",
                 "每日 01:30 备份数据库与 Certbot 目录（加密）到 CSCM_BACKUP_DIR，保留最近 7 份")
        schedule("僵死任务巡检", "cscm.tasks.system.check_stuck", "*/10 * * * *",
                 "每 10 分钟把超时仍 RUNNING 的任务标记为 FAILED，等待人工重试")

        self.stdout.write(self.style.SUCCESS(
            f"种子完成：菜单 {Menu.all_objects.count()} 条 / 角色 {Role.objects.count()} 个 / "
            f"参数 {Config.objects.count()} 条 / Beat {PeriodicTask.objects.count()} 条 / "
            f"队列 heavy·io·default 已就绪（任务编号样例 {self._next_task_no()}）"
        ))

    @staticmethod
    def _next_task_no():
        from django.utils import timezone

        today = timezone.localdate().strftime("%Y%m%d")
        seq = SslTask.all_objects.filter(task_no__startswith=f"T-{today}-").count()
        return f"T-{today}-{seq + 1:04d}"
