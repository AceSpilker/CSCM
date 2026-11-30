"""日志接口（docs/api.html 日志 · 通知 · 系统配置）：操作 / 登录 / 任务执行 / 部署日志；均支持 CSV 导出。"""
from django.db.models import Count, Q
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.common.exceptions import BizError
from apps.common.permissions import RbacPermission
from apps.common.response import ok, lt
from apps.cscm.models import Certificate, Deployment, DeploymentStep, Server, SslTask, TaskLog
from apps.cscm.views_common import csv_response, tab_counts
from apps.cscm.views_deploy import deployment_payload
from apps.cscm.views_task import _page
from apps.system.models import LoginLog, OperationLog

DT = "%Y-%m-%d %H:%M:%S"


def _op_result(o: OperationLog) -> str:
    """结果：HTTP < 400 且业务码为空 / 0 → SUCCESS，否则 FAILED。"""
    return "SUCCESS" if o.code < 400 and o.biz_code in ("", "0") else "FAILED"


def _failed_step(deployment_id: int) -> str:
    return DeploymentStep.objects.filter(deployment_id=deployment_id, step_status="FAILED").values_list("step_code", flat=True).first() or ""


# URL 资源段 → 模块中文名；自定义 action 段 → 操作名（用于操作日志「模块 / 操作」列，与原型展示一致）
RES_NAMES = {"auth": "认证登录", "users": "用户管理", "roles": "角色管理", "menus": "菜单管理", "configs": "系统配置",
             "servers": "服务器", "domains": "域名管理", "dns-providers": "DNS 服务商", "credentials": "凭据管理",
             "certificates": "证书管理", "deployments": "部署记录", "tasks": "任务管理", "schedules": "定时任务",
             "monitor": "监控告警", "channels": "通知配置", "notification-channels": "通知配置", "logs": "日志审计", "profile": "个人中心"}
ACT_NAMES = {"login": "登录", "logout": "退出登录", "refresh": "刷新令牌", "captcha": "获取验证码", "issue": "签发证书",
             "renew": "续期证书", "renew_all": "续期全部到期证书", "deploy": "部署证书", "rollback": "回滚部署", "retry": "重试任务",
             "retry_all": "重试全部失败任务", "cancel": "取消任务", "check": "执行检测", "verify": "校验证书", "export": "导出",
             "toggle": "启停", "batch": "批量操作", "ack": "确认告警", "ack_all": "全部标为已确认", "clean": "清理日志",
             "test": "发送测试", "run": "立即执行", "run_by_task": "按任务执行", "logs": "查看日志", "related": "查询关联",
             "fetch_host_key": "获取 Host Key", "nginx_check": "Nginx 检查", "scan": "扫描到期", "reset_password": "重置密码",
             "password": "修改密码", "permissions": "保存权限", "enable": "启用", "disable": "禁用", "unlock": "解锁"}
METHOD_NAMES = {"GET": "查询", "POST": "新增", "PUT": "更新", "PATCH": "更新", "DELETE": "删除"}


def _op_action(method: str, path: str):
    """返回 (模块中文名, 操作名, 对象编号)。"""
    segs = [s for s in path.split("/") if s][2:]
    res = segs[0] if segs else ""
    name = RES_NAMES.get(res, res or "系统")
    tail = segs[-1] if segs else ""
    obj_id = next((s for s in segs[1:] if s.isdigit()), "")
    if len(segs) >= 2 and not tail.isdigit() and tail in ACT_NAMES:
        act = ACT_NAMES[tail]
    else:
        act = METHOD_NAMES.get(method, method)
        if method == "GET" and not obj_id:
            act += "列表"
    return name, act, obj_id


class OperationLogViewSet(viewsets.ViewSet):
    """系统操作日志（sys_operation_log：登录、资源管理、证书操作、配置变更；保留 90 天）。"""

    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {"list": "log:operation:view", "export": "log:operation:view"}

    def _filtered(self, request):
        qs = OperationLog.objects.all().order_by("-id")
        qp = request.query_params
        if qp.get("module"):
            qs = qs.filter(module=qp["module"])
        if qp.get("user"):
            qs = qs.filter(username__icontains=qp["user"])
        if qp.get("result") == "FAILED":
            qs = qs.filter(Q(code__gte=400) | ~Q(biz_code__in=("", "0")))
        elif qp.get("result") == "SUCCESS":
            qs = qs.filter(code__lt=400, biz_code__in=("", "0"))
        if q := qp.get("search", "").strip():
            qs = qs.filter(Q(path__icontains=q) | Q(params__icontains=q) | Q(username__icontains=q))
        modules = [m["module"] for m in OperationLog.objects.values("module").annotate(n=Count("id")).order_by("module")]
        return qs, modules

    def list(self, request):
        qs, modules = self._filtered(request)
        items, total, page_no, page_size = _page(request, qs)
        return Response(ok({"list": [self._row(o) for o in items], "total": total, "page": page_no, "page_size": page_size,
                            "modules": [{"value": m, "label": RES_NAMES.get(m, m or "其他")} for m in modules]}))

    @staticmethod
    def _row(o: OperationLog) -> dict:
        module_name, action, obj_id = _op_action(o.method, o.path)
        params = (o.params or "").strip()
        return {
            "id": o.id, "time": lt(o.create_time).strftime(DT), "user": o.username or "系统",
            "module": o.module, "moduleName": module_name, "action": action, "objectId": obj_id,
            "method": o.method, "path": o.path, "params": params,
            "code": o.code, "bizCode": o.biz_code or "", "result": _op_result(o),
            "ip": o.ip, "costMs": o.cost_ms, "traceId": o.trace_id,
        }

    @action(detail=False, methods=["get"], url_path="export")
    def export(self, request):
        qs, _ = self._filtered(request)
        rows = (self._row(o) for o in qs[:10001])
        return csv_response("cscm-operation-logs",
                            ["时间", "操作人", "模块", "操作", "对象编号", "请求方法", "请求路径", "参数（已脱敏）", "IP", "HTTP 状态", "业务码", "结果", "耗时(ms)", "Trace ID"],
                            ([r["time"], r["user"], r["moduleName"], r["action"], r["objectId"], r["method"], r["path"], r["params"], r["ip"], r["code"],
                              r["bizCode"], r["result"], r["costMs"], r["traceId"]] for r in rows))


class LoginLogViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {"list": "log:operation:view", "export": "log:operation:view"}

    def _filtered(self, request):
        qs = LoginLog.objects.all().order_by("-id")
        qp = request.query_params
        if qp.get("username"):
            qs = qs.filter(username__icontains=qp["username"])
        if qp.get("tab") == "OK":
            qs = qs.filter(ok=True)
        elif qp.get("tab") == "FAIL":
            qs = qs.filter(ok=False)
        if q := qp.get("search", "").strip():
            qs = qs.filter(Q(username__icontains=q) | Q(ip__icontains=q))
        return qs

    def list(self, request):
        qs = self._filtered(request)
        items, total, page_no, page_size = _page(request, qs)
        raw = {r["ok"]: r["n"] for r in LoginLog.objects.values("ok").annotate(n=Count("id"))}
        return Response(ok({"list": [self._row(l) for l in items], "total": total, "page": page_no, "page_size": page_size,
                            "counts": {"ALL": sum(raw.values()), "OK": raw.get(True, 0), "FAIL": raw.get(False, 0)}}))

    @staticmethod
    def _row(l: LoginLog) -> dict:
        return {"id": l.id, "time": lt(l.create_time).strftime(DT), "username": l.username, "ok": l.ok,
                "msgCode": l.msg_code, "ip": l.ip, "userAgent": l.user_agent}

    @action(detail=False, methods=["get"], url_path="export")
    def export(self, request):
        rows = (self._row(l) for l in self._filtered(request)[:10001])
        return csv_response("cscm-login-logs", ["时间", "登录名", "结果", "结果码", "IP", "User-Agent"],
                            ([r["time"], r["username"], "成功" if r["ok"] else "失败", r["msgCode"], r["ip"], r["userAgent"]] for r in rows))


class TaskLogViewSet(viewsets.ViewSet):
    """任务执行日志：按任务聚合（任务号 / 类型 / 行数 / 最后一条 / 状态）；支持清理 N 天前日志。"""

    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {"list": "log:task:view", "logs": "log:task:view", "clean": "log:task:clean"}

    def list(self, request):
        qs = SslTask.objects.all().order_by("-id")
        qp = request.query_params
        if qp.get("task_type"):
            qs = qs.filter(task_type=qp["task_type"])
        if q := qp.get("search", "").strip():
            ids = list(TaskLog.objects.filter(message__icontains=q).values_list("task_id", flat=True)[:500])
            qs = qs.filter(Q(task_no__icontains=q) | Q(task_name__icontains=q) | Q(error_message__icontains=q) | Q(id__in=ids))
        items, total, page_no, page_size = _page(request, qs)
        data = []
        for t in items:
            logs = TaskLog.objects.filter(task_id=t.id).order_by("-seq")
            last = logs.first()
            data.append({
                "taskId": t.id, "taskNo": t.task_no, "taskType": t.task_type, "taskName": t.task_name,
                "taskStatus": t.task_status, "logLines": logs.count(),
                "lastMessage": (last.message[:160] if last else None),
                "lastTime": lt(last.log_time).strftime(DT) if last else None,
                "createTime": lt(t.create_time).strftime(DT),
            })
        return Response(ok({"list": data, "total": total, "page": page_no, "page_size": page_size}))

    @action(detail=True, methods=["get"])
    def logs(self, request, pk=None):
        t = SslTask.objects.filter(pk=pk).first()
        if not t:
            raise BizError(404, "SYS.NOT_FOUND", "任务不存在")
        rows = TaskLog.objects.filter(task_id=t.id).order_by("seq")
        return Response(ok([{"seq": l.seq, "level": l.level, "step": l.step, "message": l.message,
                             "logTime": lt(l.log_time).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]} for l in rows]))

    @action(detail=False, methods=["post"], url_path="clean")
    def clean(self, request):
        """清理 N 天前的任务日志（任务记录本身保留；docs 唯一物理删除场景）。"""
        from datetime import timedelta

        days = int((request.data or {}).get("days") or 90)
        if days < 1:
            raise BizError(422, "SYS.PARAM_INVALID", "保留天数须 ≥ 1")
        n = TaskLog.objects.filter(log_time__lt=timezone.now() - timedelta(days=days)).delete()[0]
        return Response(ok({"deleted": n, "days": days}))


class DeployLogViewSet(viewsets.ViewSet):
    """部署日志（按部署记录聚合：步骤输出 + 任务日志），供「部署日志」页与导出使用。"""

    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {"list": "log:deployment:view", "retrieve": "log:deployment:view", "export": "log:deployment:view"}

    def _filtered(self, request):
        qs = Deployment.all_objects.all().order_by("-id")
        qp = request.query_params
        if qp.get("tab") in ("SUCCESS", "FAILED", "ROLLED_BACK"):
            qs = qs.filter(deploy_status=qp["tab"])
        if q := qp.get("search", "").strip():
            cert_ids = list(Certificate.all_objects.filter(Q(certificate_name__icontains=q) | Q(primary_domain__icontains=q)).values_list("id", flat=True))
            server_ids = list(Server.all_objects.filter(Q(server_name__icontains=q) | Q(host__icontains=q)).values_list("id", flat=True))
            qs = qs.filter(Q(deploy_no__icontains=q) | Q(release_version__icontains=q) | Q(certificate_id__in=cert_ids) | Q(server_id__in=server_ids))
        return qs

    def list(self, request):
        base = Deployment.all_objects.all()
        qs = self._filtered(request)
        items, total, page_no, page_size = _page(request, qs)
        certs = {c.id: c for c in Certificate.all_objects.filter(id__in=[d.certificate_id for d in items])}
        servers = {s.id: s for s in Server.all_objects.filter(id__in=[d.server_id for d in items])}
        tasks = {t.id: t for t in SslTask.all_objects.filter(id__in=[d.task_id for d in items if d.task_id])}
        counts = tab_counts(base, "deploy_status", ["SUCCESS", "ROLLED_BACK", "FAILED"])
        step_stat = {s["deployment_id"]: s for s in DeploymentStep.objects.filter(deployment_id__in=[d.id for d in items]).values("deployment_id")
                     .annotate(total=Count("id"), ok=Count("id", filter=Q(step_status="SUCCESS")))}
        return Response(ok({"list": [dict(deployment_payload(d, cert=certs.get(d.certificate_id), server=servers.get(d.server_id), task=tasks.get(d.task_id)),
                                          logLines=TaskLog.objects.filter(task_id=d.task_id).count() if d.task_id else 0,
                                          stepOk=step_stat.get(d.id, {}).get("ok", 0), stepTotal=step_stat.get(d.id, {}).get("total", 0),
                                          failedStep=_failed_step(d.id))
                                    for d in items],
                            "total": total, "page": page_no, "page_size": page_size, "counts": counts}))

    def retrieve(self, request, pk=None):
        d = Deployment.all_objects.filter(pk=pk).first()
        if not d:
            raise BizError(404, "SYS.NOT_FOUND", "部署记录不存在")
        steps = DeploymentStep.objects.filter(deployment_id=d.id).order_by("step_no")
        logs = TaskLog.objects.filter(task_id=d.task_id).order_by("seq")[:500] if d.task_id else []
        return Response(ok({
            **deployment_payload(d, with_steps=True),
            "steps": [{"stepNo": s.step_no, "code": s.step_code, "status": s.step_status, "output": s.output, "durationMs": s.duration_ms,
                       "startedAt": lt(s.started_at).strftime(DT) if s.started_at else None,
                       "finishedAt": lt(s.finished_at).strftime(DT) if s.finished_at else None} for s in steps],
            "logs": [{"seq": l.seq, "level": l.level, "step": l.step, "message": l.message, "logTime": lt(l.log_time).strftime(DT)} for l in logs],
        }))

    @action(detail=False, methods=["get"], url_path="export")
    def export(self, request):
        items = list(self._filtered(request)[:10001])
        certs = {c.id: c for c in Certificate.all_objects.filter(id__in=[d.certificate_id for d in items][:2000])}
        servers = {s.id: s for s in Server.all_objects.filter(id__in=[d.server_id for d in items][:2000])}
        rows = (deployment_payload(d, cert=certs.get(d.certificate_id), server=servers.get(d.server_id)) for d in items)
        return csv_response("cscm-deploy-logs",
                            ["部署编号", "证书", "目标服务器", "版本", "状态", "Nginx 检查", "健康检查", "失败步骤", "失败原因", "部署时间", "回滚时间"],
                            ([r["deployNo"], r["certName"], r["serverName"], r["version"], r["deployStatus"], r["nginxCheck"], r["healthCheck"],
                              _failed_step(r["id"]), r["error"] or "", r["deployTime"], r["rollbackTime"]] for r in rows))
