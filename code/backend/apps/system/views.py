"""系统管理接口：认证（login / captcha / refresh / logout / me）+ 用户 / 角色 / 权限 / 参数（docs/api.html）。"""
import re

from django.contrib.auth import authenticate
from django.db import transaction
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.system.auth import issue_tokens, login_locked, new_captcha, record_login_fail, verify_captcha, clear_login_fail
from apps.common.exceptions import BizError, ParamInvalid
from apps.common.models import fill_audit_user
from apps.common.permissions import RbacPermission, user_permissions
from apps.common.response import ok, lt
from apps.system.models import Config, LoginLog, Menu, Role, User


# --------------------------------------------------------------------- 序列化
def _dt(v):
    return lt(v).strftime("%Y-%m-%d %H:%M:%S") if v else None


def user_payload(u: User, detail: bool = False) -> dict:
    data = {
        "id": u.id, "username": u.username, "nickname": u.nickname, "email": u.email,
        "phone": u.phone, "avatar": u.avatar, "status": u.status,
        "lastLogin": _dt(u.last_login), "lastLoginIp": u.last_login_ip,
        "createTime": _dt(u.create_time),
        "roleIds": list(u.roles.filter(status=True, del_flag=False).values_list("id", flat=True)),
        "superuser": u.is_superuser,
        "roles": [r.name for r in u.roles.filter(status=True, del_flag=False)],
    }
    if detail:
        data["permissions"] = sorted(user_permissions(u))
    return data


def menu_payload(m: Menu) -> dict:
    return {"id": m.id, "name": m.name, "title": m.title, "type": m.menu_type, "icon": m.icon,
            "path": m.path, "component": m.component, "permission": m.permission,
            "hidden": not m.visible, "order": m.order_num, "parentId": m.parent_id}


def build_route_tree(user) -> list[dict]:
    """动态菜单树（docs/frontend.html：菜单由 sys_menu 下发，前端只注册组件）。"""
    menus = (Menu.objects.filter(roles__users=user, roles__status=True, roles__del_flag=False,
                                 menu_type__in=(Menu.TYPE_DIR, Menu.TYPE_MENU))
             .distinct().order_by("order_num", "id"))
    nodes = {m.id: {**menu_payload(m), "children": []} for m in menus}
    roots = []
    for m in menus:
        node = nodes[m.id]
        if m.parent_id in nodes:
            nodes[m.parent_id]["children"].append(node)
        else:
            roots.append(node)
    # 目录只有一个子菜单时折叠（体验约定）
    for node in nodes.values():
        if node["children"] and len(node["children"]) == 1 and node["children"][0]["children"]:
            pass                                  # 保持多层结构，前端自行渲染
    return roots


# --------------------------------------------------------------------- 认证
@api_view(["GET"])
@permission_classes([AllowAny])
def captcha(request):
    key, image = new_captcha()
    return Response(ok({"key": key, "image": image}))


@api_view(["POST"])
@permission_classes([AllowAny])
def login(request):
    body = request.data or {}
    username = (body.get("userName") or body.get("username") or "").strip()
    password = body.get("password") or ""
    if not username or not password:
        raise ParamInvalid(errors=[{"field": "userName", "msgCode": "SYS.REQUIRED", "msg": "用户名与密码必填"}])
    ip = request.META.get("REMOTE_ADDR", "")
    ua = (request.META.get("HTTP_USER_AGENT", "") or "")[:250]

    def _log(ok_flag, msg_code):
        LoginLog.objects.create(username=username, ok=ok_flag, msg_code=msg_code, ip=ip, user_agent=ua)

    if not verify_captcha(body.get("captchaKey", ""), body.get("captchaCode", "")):
        _log(False, "AUTH.CAPTCHA_INVALID")
        raise BizError(422, "AUTH.CAPTCHA_INVALID", "验证码错误或已过期")
    if login_locked(username):
        _log(False, "AUTH.LOCKED")
        raise BizError(429, "AUTH.LOCKED", "连续失败次数过多，账号已临时锁定，请稍后再试")

    user = authenticate(request, username=username, password=password)
    if user is None:
        fails = record_login_fail(username)
        _log(False, "AUTH.LOGIN_FAILED")
        raise BizError(401, "AUTH.LOGIN_FAILED",
                       "用户名或密码错误" + (f"（连续失败 {fails} 次，达上限将锁定）" if fails >= 3 else ""))
    if not user.status:
        _log(False, "AUTH.ACCOUNT_DISABLED")
        raise BizError(403, "AUTH.ACCOUNT_DISABLED", "账号已停用，请联系管理员")

    clear_login_fail(username)
    user.last_login_ip = ip
    user.last_login = timezone.now()
    user.save(update_fields=["last_login_ip", "last_login"])
    _log(True, "SYS.OK")
    return Response(ok({**issue_tokens(user), "user": user_payload(user, detail=True)}))


@api_view(["POST"])
@permission_classes([AllowAny])
def refresh(request):
    raw = (request.data or {}).get("refreshToken", "")
    if not raw:
        raise ParamInvalid(errors=[{"field": "refreshToken", "msgCode": "SYS.REQUIRED", "msg": "refreshToken 必填"}])
    try:
        token = RefreshToken(raw)
        token.blacklist()
        return Response(ok({"token": str(token.access_token), "refreshToken": str(token)}))
    except TokenError as exc:
        raise BizError(401, "AUTH.REFRESH_INVALID", "刷新凭证无效，请重新登录") from exc


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout(request):
    raw = (request.data or {}).get("refreshToken", "")
    if raw:
        try:
            RefreshToken(raw).blacklist()
        except TokenError:
            pass
    return Response(ok(None, "AUTH.LOGGED_OUT"))


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me(request):
    u = request.user
    return Response(ok({**user_payload(u, detail=True), "menus": build_route_tree(u)}))


@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def change_password(request):
    old = request.data.get("oldPassword", "")
    new = request.data.get("newPassword", "")
    u = request.user
    if not u.check_password(old):
        raise BizError(422, "AUTH.PASSWORD_WRONG", "原密码不正确")
    min_len = 8
    c = Config.objects.filter(key="password.min_length").first()
    if c and c.value.isdigit():
        min_len = int(c.value)
    if len(new) < min_len:
        raise ParamInvalid(errors=[{"field": "newPassword", "msgCode": "SYS.MIN_LENGTH", "msg": f"新密码至少 {min_len} 位"}])
    if new == old:
        raise ParamInvalid(errors=[{"field": "newPassword", "msgCode": "SYS.SAME_PASSWORD", "msg": "新密码不能与原密码相同"}])
    u.set_password(new)
    fill_audit_user(u, u.id)
    u.save(update_fields=["password", "update_by", "update_time"])
    return Response(ok(None, "AUTH.PASSWORD_CHANGED"))


@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def profile(request):
    """个人中心：修改当前登录用户的昵称 / 邮箱 / 手机。"""
    u = request.user
    body = request.data or {}
    email = (body.get("email") or "").strip()
    if email and ("@" not in email or "." not in email.split("@")[-1]):
        raise ParamInvalid(errors=[{"field": "email", "msgCode": "SYS.PARAM_INVALID", "msg": "邮箱格式不正确"}])
    phone = (body.get("phone") or "").strip()
    if phone and not re.fullmatch(r"\+?[\d\- ]{5,20}", phone):
        raise ParamInvalid(errors=[{"field": "phone", "msgCode": "SYS.PARAM_INVALID", "msg": "手机号格式不正确"}])
    u.nickname = (body.get("nickname") or "").strip() or u.nickname
    u.email, u.phone = email, phone
    fill_audit_user(u, u.id)
    u.save(update_fields=["nickname", "email", "phone", "update_by", "update_time"])
    return Response(ok(user_payload(u, detail=True), "SYS.UPDATED"))


# --------------------------------------------------------------------- 用户管理
class UserViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {"list": "system:user:list", "create": "system:user:create",
                        "update": "system:user:update", "destroy": "system:user:delete",
                        "reset_password": "system:user:resetPwd"}
    RF = "%Y-%m-%d %H:%M:%S"

    def list(self, request):
        from django.db.models import Count, Q

        base = User.objects.all()
        qs = base.order_by("-id")
        qp = request.query_params
        if qp.get("tab") == "ENABLED":
            qs = qs.filter(status=True)
        elif qp.get("tab") == "DISABLED":
            qs = qs.filter(status=False)
        if qp.get("role"):
            qs = qs.filter(roles__id=qp["role"])
        if q := qp.get("search", "").strip():
            qs = qs.filter(Q(username__icontains=q) | Q(nickname__icontains=q) | Q(email__icontains=q))
        items, total, page_no, page_size = self._paginate(request, qs.distinct())
        raw = {r["status"]: r["n"] for r in base.values("status").annotate(n=Count("id"))}
        roles = [{"id": r.id, "name": r.name, "code": r.code} for r in Role.objects.all().order_by("id")]
        return Response(ok({"list": [user_payload(u) for u in items],
                            "total": total, "page": page_no, "page_size": page_size, "roles": roles,
                            "counts": {"ALL": sum(raw.values()), "ENABLED": raw.get(True, 0), "DISABLED": raw.get(False, 0)}}))

    def create(self, request):
        body = request.data or {}
        username = (body.get("username") or "").strip()
        if not username:
            raise ParamInvalid(errors=[{"field": "username", "msgCode": "SYS.REQUIRED", "msg": "用户名必填"}])
        if User.all_objects.filter(username=username).exists():
            raise BizError(1001, "SYS.DUPLICATE", "用户名已存在")
        with transaction.atomic():
            u = User(username=username, nickname=body.get("nickname", ""), email=body.get("email", ""),
                     phone=body.get("phone", ""), is_staff=True)
            u.set_password(body.get("password") or self._init_password())
            fill_audit_user(u, request.user.id)
            u.save()
            self._set_roles(u, body.get("roles", []))
        return Response(ok(user_payload(u)), status=200)

    def partial_update(self, request, pk=None):
        return self.update(request, pk)      # PATCH 与 PUT 等价（docs/api.html：PATCH 可改开关 / 备注）

    def update(self, request, pk=None):
        u = User.objects.filter(pk=pk).first()
        if not u:
            raise BizError(404, "SYS.NOT_FOUND", "用户不存在")
        body = request.data or {}
        if "status" in body and not body["status"] and u.id == request.user.id:
            raise BizError(1001, "SYS.FORBIDDEN", "不能禁用当前登录账号")
        for f in ("nickname", "email", "phone"):
            if f in body:
                setattr(u, f, body[f])
        if "status" in body:
            u.status = bool(body["status"])
        if body.get("password"):                     # 编辑时可选重置密码（留空不改）
            if len(body["password"]) < 8:
                raise ParamInvalid(errors=[{"field": "password", "msgCode": "SYS.MIN_LENGTH", "msg": "密码至少 8 位"}])
            u.set_password(body["password"])
        kick = bool(body.get("password")) or ("status" in body and not body["status"])
        fill_audit_user(u, request.user.id)
        u.save()
        if "roles" in body:
            self._set_roles(u, body["roles"])
        if kick:
            from apps.system.auth import invalidate_sessions

            invalidate_sessions(u)      # 改密 / 禁用后旧会话立即失效
        return Response(ok(user_payload(u)))

    def destroy(self, request, pk=None):
        u = User.objects.filter(pk=pk).first()
        if not u:
            raise BizError(404, "SYS.NOT_FOUND", "用户不存在")
        if u.is_superuser or u.id == request.user.id:
            raise BizError(1001, "SYS.FORBIDDEN", "超级管理员不可删除" if u.is_superuser else "不能删除当前登录账号")
        u.username = f"{u.username}__del__{u.id}"    # 释放唯一键（docs/database.html）
        u.mark_deleted(request.user.id)
        u.save(update_fields=["username"])
        return Response(ok(None))

    @action(detail=True, methods=["post"], url_path="reset_password")
    def reset_password(self, request, pk=None):
        u = User.objects.filter(pk=pk).first()
        if not u:
            raise BizError(404, "SYS.NOT_FOUND", "用户不存在")
        new = request.data.get("password") or self._init_password()
        if len(new) < 8:
            raise ParamInvalid(errors=[{"field": "password", "msgCode": "SYS.MIN_LENGTH", "msg": "密码至少 8 位"}])
        from apps.system.auth import invalidate_sessions

        u.set_password(new)
        fill_audit_user(u, request.user.id)
        u.save(update_fields=["password"])
        invalidate_sessions(u)          # 旧会话全部失效
        return Response(ok({"password": new}))

    def _set_roles(self, u, role_ids):
        u.roles.set(Role.objects.filter(id__in=role_ids))

    @staticmethod
    def _init_password() -> str:
        """初始密码取参数 sys.user.initPassword（docs：首次登录后须修改）。"""
        c = Config.objects.filter(key="sys.user.initPassword").first()
        return (c.value if c and c.value else "Basic@2026")

    @staticmethod
    def _paginate(request, qs):
        from rest_framework.pagination import PageNumberPagination

        p = PageNumberPagination()
        p.page_size_query_param = "page_size"
        items = p.paginate_queryset(qs, request)
        return items, p.page.paginator.count, p.page.number, p.get_page_size(request)


# --------------------------------------------------------------------- 角色管理
class RoleViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {"list": "system:role:list", "create": "system:role:create",
                        "update": "system:role:update", "destroy": "system:role:delete"}

    BUILTIN = {"super_admin", "sys_admin", "cert_admin", "ops", "viewer"}

    @classmethod
    def _payload(cls, r: Role) -> dict:
        menus = r.menus.all()
        return {"id": r.id, "name": r.name, "code": r.code, "status": r.status, "remark": r.remark,
                "builtin": r.code in cls.BUILTIN,
                "menuIds": list(menus.values_list("id", flat=True)),
                "permCount": menus.exclude(permission="").count(),
                "userCount": r.users.filter(del_flag=False).count(), "createTime": _dt(r.create_time)}

    def list(self, request):
        return Response(ok([self._payload(r) for r in Role.objects.all().order_by("id")]))

    def create(self, request):
        return Response(ok(self._save(request)))

    def partial_update(self, request, pk=None):
        return self.update(request, pk)      # PATCH 与 PUT 等价（docs/api.html：PATCH 可改开关 / 备注）

    def update(self, request, pk=None):
        return Response(ok(self._save(request, pk)))

    @transaction.atomic
    def _save(self, request, pk=None):
        body = request.data or {}
        role = Role.objects.filter(pk=pk).first() if pk else Role()
        if pk and role.code == "super_admin":
            raise BizError(1001, "SYS.FORBIDDEN", "超级管理员始终拥有全部权限，不可修改")
        role.name = body.get("name", role.name or "")
        if not role.name:
            raise ParamInvalid(errors=[{"field": "name", "msgCode": "SYS.REQUIRED", "msg": "角色名称必填"}])
        if not pk:
            role.code = body.get("code") or ""
            if not role.code:
                raise ParamInvalid(errors=[{"field": "code", "msgCode": "SYS.REQUIRED", "msg": "角色编码必填"}])
            if Role.all_objects.filter(code=role.code).exists():
                raise BizError(1001, "SYS.DUPLICATE", "角色编码已存在")
            role.remark = body.get("remark", "")
        else:
            if "remark" in body:
                role.remark = body["remark"]
            if "status" in body:
                role.status = bool(body["status"])
        fill_audit_user(role, request.user.id)
        role.save()
        if "menuIds" in body:
            role.menus.set(Menu.objects.filter(id__in=body["menuIds"]))
        return self._payload(role)

    def destroy(self, request, pk=None):
        role = Role.objects.filter(pk=pk).first()
        if not role:
            raise BizError(404, "SYS.NOT_FOUND", "角色不存在")
        if role.code == "super_admin":
            raise BizError(1001, "SYS.FORBIDDEN", "内置角色不可删除")
        if role.users.exists():
            raise BizError(1001, "SYS.IN_USE", "角色已分配用户，请先移除")
        role.mark_deleted(request.user.id)
        return Response(ok(None))


# --------------------------------------------------------------------- 菜单 / 权限管理
class MenuViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {"list": "system:menu:list", "create": "system:menu:create",
                        "update": "system:menu:update", "destroy": "system:menu:delete", "sync": "system:menu:update"}

    def list(self, request):
        menus = Menu.objects.all().order_by("order_num", "id")
        tree, nodes = [], {}
        for m in menus:
            nodes[m.id] = {**menu_payload(m), "children": []}
        for m in menus:
            (nodes[m.parent_id]["children"] if m.parent_id in nodes else tree).append(nodes[m.id])
        return Response(ok(tree))

    @action(detail=False, methods=["get"], url_path="sync")
    def sync(self, request):
        """从代码同步：扫描路由中各 ViewSet 声明的 rbac_permissions，找出尚未登记为权限点的权限串。"""
        from apps.cscm import urls as cscm_urls
        from apps.system import urls as system_urls

        declared: dict[str, list[str]] = {}
        for source in (cscm_urls.router, system_urls.router):
            for prefix, viewset, _basename in source.registry:
                for action, perm in (getattr(viewset, "rbac_permissions", None) or {}).items():
                    if perm:
                        declared.setdefault(perm, []).append(f"{prefix}:{action}")
        registered = set(Menu.objects.exclude(permission="").values_list("permission", flat=True))
        missing = [{"permission": p, "usedBy": sorted(v)} for p, v in sorted(declared.items()) if p not in registered]
        return Response(ok({"declared": len(declared), "registered": len(registered), "missing": missing}))

    def create(self, request):
        return Response(ok(menu_payload(self._save(request))))

    def partial_update(self, request, pk=None):
        return self.update(request, pk)      # PATCH 与 PUT 等价（docs/api.html：PATCH 可改开关 / 备注）

    def update(self, request, pk=None):
        return Response(ok(menu_payload(self._save(request, pk))))

    def _save(self, request, pk=None):
        body = request.data or {}
        menu = Menu.objects.filter(pk=pk).first() if pk else Menu()
        for f in ("name", "title", "menu_type", "icon", "path", "component", "permission"):
            if f in body:
                setattr(menu, f, body.get(f) or "")
        if not pk:
            if Menu.all_objects.filter(name=body.get("name", "")).exists():
                raise BizError(1001, "SYS.DUPLICATE", "路由名已存在")
        if "visible" in body:
            menu.visible = bool(body["visible"])
        if "order" in body:
            menu.order_num = int(body["order"] or 0)
        if "parentId" in body:
            menu.parent_id = body["parentId"] or None
        fill_audit_user(menu, request.user.id)
        menu.save()
        return menu

    def destroy(self, request, pk=None):
        menu = Menu.objects.filter(pk=pk).first()
        if not menu:
            raise BizError(404, "SYS.NOT_FOUND", "菜单不存在")
        if menu.children.exists():
            raise BizError(1001, "SYS.IN_USE", "存在子菜单，请先删除子节点")
        menu.mark_deleted(request.user.id)
        return Response(ok(None))


# --------------------------------------------------------------------- 参数配置
class ConfigViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {"list": "system:config:list", "update": "system:config:update"}

    def list(self, request):
        data = [{"id": c.id, "key": c.key, "name": c.name, "value": c.value,
                 "isBuiltin": c.is_builtin} for c in Config.objects.all().order_by("key")]
        return Response(ok(data))

    def partial_update(self, request, pk=None):
        return self.update(request, pk)      # PATCH 与 PUT 等价（docs/api.html：PATCH 可改开关 / 备注）

    def update(self, request, pk=None):
        c = Config.objects.filter(pk=pk).first()
        if not c:
            raise BizError(404, "SYS.NOT_FOUND", "参数不存在")
        c.value = str(request.data.get("value", ""))
        fill_audit_user(c, request.user.id)
        c.save(update_fields=["value"])
        return Response(ok({"id": c.id, "key": c.key, "value": c.value}))


# --------------------------------------------------------------------- 服务状态（侧边栏 / 仪表盘）
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def system_status(request):
    """运行状态：MySQL / Redis / Broker / Celery worker / Beat 最近调度 / Certbot 版本。结果缓存 60s，避免频繁探测。"""
    import subprocess

    from celery import current_app
    from django.core.cache import cache

    from apps.cscm.models import SslTask

    cached = cache.get("sys:status")
    if cached:
        return Response(ok(cached))
    out = {"mysql": False, "mysqlVersion": None, "redis": False, "broker": False, "workers": 0, "beatLastRun": None, "certbotVersion": None}
    try:
        from django.db import connection

        with connection.cursor() as cur:
            cur.execute("SELECT VERSION()")
            out["mysqlVersion"] = (cur.fetchone()[0] or "").split("-")[0][:16] or None
        out["mysql"] = True
    except Exception:  # noqa: BLE001
        out["mysql"] = False
    try:
        cache.set("sys:status:probe", "1", 5)
        out["redis"] = cache.get("sys:status:probe") == "1"
    except Exception:  # noqa: BLE001
        out["redis"] = False
    try:
        conn = current_app.connection()
        conn.ensure_connection(max_retries=0)
        conn.release()
        out["broker"] = True
        try:
            pong = current_app.control.inspect(timeout=0.8).ping() or {}
            out["workers"] = len(pong)
        except Exception:  # noqa: BLE001
            out["workers"] = 0
    except Exception:  # noqa: BLE001
        out["broker"] = False
    last = SslTask.objects.filter(trigger_type="scheduled").order_by("-id").first()
    out["beatLastRun"] = lt(last.create_time).strftime("%Y-%m-%d %H:%M") if last else None
    try:
        import os

        certbot_bin = os.environ.get("CSCM_CERTBOT_BIN", "certbot")
        res = subprocess.run([certbot_bin, "--version"], capture_output=True, text=True, timeout=3)
        out["certbotVersion"] = (res.stdout.strip().replace("certbot ", "") or None) if res.returncode == 0 else None
    except Exception:  # noqa: BLE001
        out["certbotVersion"] = None
    cache.set("sys:status", out, 60)
    return Response(ok(out))
