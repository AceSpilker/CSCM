"""CSCM 业务路由（docs/api.html）：/api/v1/{servers,credentials,domains,dns-providers,tasks,...}。"""
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.cscm import views_cert, views_deploy, views_logs, views_monitor, views_notify, views_ops, views_resource, views_task

router = DefaultRouter(trailing_slash=True)
router.register("servers", views_resource.ServerViewSet, basename="cscm-server")
router.register("credentials", views_resource.CredentialViewSet, basename="cscm-credential")
router.register("domains", views_resource.DomainViewSet, basename="cscm-domain")
router.register("dns-providers", views_resource.DnsProviderViewSet, basename="cscm-provider")
router.register("certificates", views_cert.CertificateViewSet, basename="cscm-certificate")
router.register("deployments", views_deploy.DeploymentViewSet, basename="cscm-deployment")
router.register("tasks", views_task.TaskViewSet, basename="cscm-task")
router.register("renewal", views_ops.RenewalViewSet, basename="cscm-renewal")
router.register("alerts", views_monitor.MonitorAlertViewSet, basename="cscm-alert")
router.register("monitor/expiry", views_monitor.MonitorExpiryView, basename="cscm-expiry")
router.register("monitor/https", views_monitor.MonitorHttpsView, basename="cscm-https-mon")
router.register("monitor/servers", views_monitor.MonitorServersView, basename="cscm-srv-mon")
router.register("dashboard", views_monitor.DashboardView, basename="cscm-dashboard")
router.register("logs/operations", views_logs.OperationLogViewSet, basename="cscm-oplog")
router.register("logs/login", views_logs.LoginLogViewSet, basename="cscm-loginlog")
router.register("logs/tasks", views_logs.TaskLogViewSet, basename="cscm-tasklog")
router.register("logs/deployments", views_logs.DeployLogViewSet, basename="cscm-deploylog")
router.register("channels", views_notify.ChannelViewSet, basename="cscm-channel")
# 兼容旧前端 / 脚本的别名路由（docs/api.html 以 /api/v1/channels/ 为准）
router.register("notification-channels", views_notify.ChannelViewSet, basename="cscm-channel-alias")
router.register("schedules", views_ops.ScheduleViewSet, basename="cscm-schedule")

urlpatterns = router.urls
