"""系统管理接口：认证（login / captcha / refresh / logout / me）+ 用户 / 角色 / 权限 / 参数（docs/api.html）。"""
from django.contrib.auth import authenticate
from django.db import transaction
from rest_framework import viewsets
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.system.auth import issue_tokens, login_locked, new_captcha, record_login_fail, verify_captcha, clear_login_fail
from apps.common.exceptions import BizError, ParamInvalid
from apps.common.models import fill_audit_user
from apps.common.permissions import RbacPermission, user_permissions
from apps.common.response import ok
from apps.system.models import Config, LoginLog, Menu, Role, User


# --------------------------------------------------------------------- 序列化
def _dt(v):
    return v.strftime("%Y-%m-%d %H:%M:%S") if v else None


def user_payload(u: User, detail: bool = False) -> dict:
    data = {
        "id": u.id, "username": u.username, "nickname": u.nickname, "email": u.email,
        "phone": u.phone, "avatar": u.avatar, "status": u.status,
        "lastLogin": _dt(u.last_login), "lastLoginIp": u.last_login_ip,
        "createTime": _dt(u.create_time),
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
    user.save(update_fields=["last_login_ip"])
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
    if len(new) < 8:
        raise ParamInvalid(errors=[{"field": "newPassword", "msgCode": "SYS.MIN_LENGTH", "msg": "新密码至少 8 位"}])
    u.set_password(new)
    u.save(update_fields=["password"])
    return Response(ok(None, "AUTH.PASSWORD_CHANGED"))


# --------------------------------------------------------------------- 用户管理
class UserViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {"list": "system:user:list", "create": "system:user:create",
                        "update": "system:user:update", "destroy": "system:user:delete",
                        "reset_password": "system:user:resetPwd"}
    RF = "%Y-%m-%d %H:%M:%S"

    def list(self, request):
        qs = User.objects.all().order_by("-id")
        q = request.query_params.get("search", "").strip()
        if q:
            from django.db.models import Q

            qs = qs.filter(Q(username__icontains=q) | Q(nickname__icontains=q) | Q(email__icontains=q))
        items, total, page_no, page_size = self._paginate(request, qs)
        return Response(ok({"list": [user_payload(u) for u in items],
                            "total": total, "page": page_no, "page_size": page_size}))

    def create(self, request):
        body = request.data or {}
        username = (body.get("username") or "").strip()
        if not username:
            raise ParamInvalid(errors=[{"field": "username", "msgCode": "SYS.REQUIRED", "msg": "用户名必填"}])
        if User.all_objects.filter(username=username).exists():
            raise BizError(400, "SYS.DUPLICATE", "用户名已存在")
        with transaction.atomic():
            u = User(username=username, nickname=body.get("nickname", ""), email=body.get("email", ""),
                     phone=body.get("phone", ""), is_staff=True)
            u.set_password(body.get("password") or "Basic@2026")
            fill_audit_user(u, request.user.id)
            u.save()
            self._set_roles(u, body.get("roles", []))
        return Response(ok(user_payload(u)), status=200)

    def update(self, request, pk=None):
        u = User.objects.filter(pk=pk).first()
        if not u:
            raise BizError(404, "SYS.NOT_FOUND", "用户不存在")
        body = request.data or {}
        for f in ("nickname", "email", "phone"):
            if f in body:
                setattr(u, f, body[f])
        if "status" in body:
            u.status = bool(body["status"])
        fill_audit_user(u, request.user.id)
        u.save()
        if "roles" in body:
            self._set_roles(u, body["roles"])
        return Response(ok(user_payload(u)))

    def destroy(self, request, pk=None):
        u = User.objects.filter(pk=pk).first()
        if not u:
            raise BizError(404, "SYS.NOT_FOUND", "用户不存在")
        if u.is_superuser:
            raise BizError(400, "SYS.FORBIDDEN", "超级管理员不可删除")
        u.username = f"{u.username}__del__{u.id}"    # 释放唯一键（docs/database.html）
        u.mark_deleted(request.user.id)
        u.save(update_fields=["username"])
        return Response(ok(None))

    def reset_password(self, request, pk=None):
        u = User.objects.filter(pk=pk).first()
        if not u:
            raise BizError(404, "SYS.NOT_FOUND", "用户不存在")
        new = request.data.get("password") or "Basic@2026"
        u.set_password(new)
        fill_audit_user(u, request.user.id)
        u.save(update_fields=["password"])
        return Response(ok({"password": new}))

    def _set_roles(self, u, role_ids):
        u.roles.set(Role.objects.filter(id__in=role_ids))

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

    @staticmethod
    def _payload(r: Role) -> dict:
        return {"id": r.id, "name": r.name, "code": r.code, "status": r.status, "remark": r.remark,
                "menuIds": list(r.menus.values_list("id", flat=True)),
                "userCount": r.users.count(), "createTime": _dt(r.create_time)}

    def list(self, request):
        return Response(ok([self._payload(r) for r in Role.objects.all().order_by("id")]))

    def create(self, request):
        return Response(ok(self._save(request)))

    def update(self, request, pk=None):
        return Response(ok(self._save(request, pk)))

    @transaction.atomic
    def _save(self, request, pk=None):
        body = request.data or {}
        role = Role.objects.filter(pk=pk).first() if pk else Role()
        role.name = body.get("name", role.name or "")
        if not role.name:
            raise ParamInvalid(errors=[{"field": "name", "msgCode": "SYS.REQUIRED", "msg": "角色名称必填"}])
        if not pk:
            role.code = body.get("code") or ""
            if not role.code:
                raise ParamInvalid(errors=[{"field": "code", "msgCode": "SYS.REQUIRED", "msg": "角色编码必填"}])
            if Role.all_objects.filter(code=role.code).exists():
                raise BizError(400, "SYS.DUPLICATE", "角色编码已存在")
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
            raise BizError(400, "SYS.FORBIDDEN", "内置角色不可删除")
        if role.users.exists():
            raise BizError(400, "SYS.IN_USE", "角色已分配用户，请先移除")
        role.mark_deleted(request.user.id)
        return Response(ok(None))


# --------------------------------------------------------------------- 菜单 / 权限管理
class MenuViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {"list": "system:menu:list", "create": "system:menu:create",
                        "update": "system:menu:update", "destroy": "system:menu:delete"}

    def list(self, request):
        menus = Menu.objects.all().order_by("order_num", "id")
        tree, nodes = [], {}
        for m in menus:
            nodes[m.id] = {**menu_payload(m), "children": []}
        for m in menus:
            (nodes[m.parent_id]["children"] if m.parent_id in nodes else tree).append(nodes[m.id])
        return Response(ok(tree))

    def create(self, request):
        return Response(ok(menu_payload(self._save(request))))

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
                raise BizError(400, "SYS.DUPLICATE", "路由名已存在")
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
            raise BizError(400, "SYS.IN_USE", "存在子菜单，请先删除子节点")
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

    def update(self, request, pk=None):
        c = Config.objects.filter(pk=pk).first()
        if not c:
            raise BizError(404, "SYS.NOT_FOUND", "参数不存在")
        c.value = str(request.data.get("value", ""))
        fill_audit_user(c, request.user.id)
        c.save(update_fields=["value"])
        return Response(ok({"id": c.id, "key": c.key, "value": c.value}))
