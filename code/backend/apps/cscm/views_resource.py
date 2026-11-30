"""资源管理接口（docs/api.html 服务器与 SSH 凭证 / 域名与 DNS 服务商）。

约定：DELETE 一律逻辑删除；测试连接同步返回（modules：测试连接（同步）），
全量检测类返回 202 + 任务号；凭证字段永不回显明文（留空表示不修改）。
"""
from django.db import transaction
from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.common.crypto import SecretBox, load_master_keys
from apps.common.exceptions import BizError, ParamInvalid
from apps.common.models import fill_audit_user
from apps.common.permissions import RbacPermission
from apps.common.response import ok
from apps.cscm.errors import err
from apps.cscm.models import Domain, DnsProvider, SshCredential, Server
from apps.cscm.services import resource as res
from apps.cscm.services.ssh import check_server
from apps.cscm.tasks.framework import submit, task_payload

DT = "%Y-%m-%d %H:%M:%S"


class ServerViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {
        "list": "resource:server:view", "retrieve": "resource:server:view",
        "create": "resource:server:create", "update": "resource:server:update",
        "destroy": "resource:server:delete", "test": "resource:server:test",
        "check": "resource:server:check",
    }

    def list(self, request):
        qs = Server.objects.all().order_by("-id")
        if status := request.query_params.get("status", ""):
            qs = qs.filter(status=status)
        if tab := request.query_params.get("tab", ""):
            if tab == "ONLINE":
                qs = qs.filter(ssh_status="ONLINE")
            elif tab == "OFFLINE":
                qs = qs.filter(ssh_status="OFFLINE")
            elif tab == "DISABLED":
                qs = qs.filter(status="DISABLED")
        if q := request.query_params.get("search", "").strip():
            from django.db.models import Q

            qs = qs.filter(Q(server_name__icontains=q) | Q(host__icontains=q) | Q(ssh_username__icontains=q))
        items, total, page_no, page_size = paginate(request, qs)
        return Response(ok({"list": [res.server_payload(s) for s in items],
                            "total": total, "page": page_no, "page_size": page_size}))

    def retrieve(self, request, pk=None):
        server = Server.objects.filter(pk=pk).first()
        if not server:
            raise err(3002, "SERVER.NOT_FOUND", "服务器不存在")
        return Response(ok(res.server_payload(server)))

    def create(self, request):
        body = request.data or {}
        required = [("serverName", "服务器名称"), ("host", "地址"), ("sshUsername", "SSH 用户"),
                    ("credentialId", "SSH 凭证"), ("hostKeyFingerprint", "Host Key 指纹")]
        errors = [{"field": f, "msgCode": "SYS.REQUIRED"} for f, _label in required if not body.get(f)]
        if errors:
            raise ParamInvalid(message="必填字段缺失", errors=errors)
        if Server.all_objects.filter(server_name=body["serverName"]).exists():
            raise err(400, "SYS.DUPLICATE", "服务器名称已存在")
        cred = SshCredential.objects.filter(id=body["credentialId"]).first()
        if not cred:
            raise ParamInvalid(message="SSH 凭证不存在", errors=[{"field": "credentialId", "msgCode": "SYS.INVALID"}])
        fp = body["hostKeyFingerprint"].strip()
        if not fp.startswith("SHA256:") and not fp.startswith("ssh-"):
            raise ParamInvalid(message="指纹格式非法", errors=[{"field": "hostKeyFingerprint", "msgCode": "SYS.INVALID"}])
        server = Server(
            server_name=body["serverName"], host=body["host"],
            ssh_port=int(body.get("sshPort") or 22), ssh_username=body["sshUsername"],
            credential_id=cred.id, host_key_fingerprint=fp,
            host_key_type=body.get("hostKeyType", "ssh-ed25519"),
            os_type=body.get("osType", "ubuntu"), remark=body.get("remark", ""),
            nginx_path=body.get("nginxPath") or "/usr/sbin/nginx",
            nginx_reload_method=body.get("nginxReloadMethod") or "signal",
            ssl_base_path=body.get("sslBasePath") or "/etc/nginx/ssl",
        )
        fill_audit_user(server, request.user.id)
        server.save()
        return Response(ok(res.server_payload(server)))

    def update(self, request, pk=None):
        server = Server.objects.filter(pk=pk).first()
        if not server:
            raise err(3002, "SERVER.NOT_FOUND", "服务器不存在")
        body = request.data or {}
        for f in ("host", "sshUsername", "osType", "remark", "nginxPath", "nginxReloadMethod", "sslBasePath"):
            if f in body:
                setattr(server, f, body[f])
        if "sshPort" in body:
            server.ssh_port = int(body["sshPort"] or 22)
        if "status" in body:
            server.status = body["status"]
        if "credentialId" in body and body["credentialId"]:
            server.credential_id = body["credentialId"]
        if "hostKeyFingerprint" in body and body["hostKeyFingerprint"]:
            server.host_key_fingerprint = body["hostKeyFingerprint"].strip()
        fill_audit_user(server, request.user.id)
        server.save()
        return Response(ok(res.server_payload(server)))

    def destroy(self, request, pk=None):
        server = Server.objects.filter(pk=pk).first()
        if not server:
            raise err(3002, "SERVER.NOT_FOUND", "服务器不存在")
        res.server_delete(server, request.user.id)
        return Response(ok(None))

    @action(detail=True, methods=["post"])
    def test(self, request, pk=None):
        """测试连接（同步，docs/modules.html）：SSH 连接 + Host Key 严格校验。"""
        server = Server.objects.filter(pk=pk).first()
        if not server:
            raise err(3002, "SERVER.NOT_FOUND", "服务器不存在")
        result = check_server(server)
        if result.get("ssh") != "ONLINE":
            raise err(3002, "SERVER.UNREACHABLE", result.get("error", "SSH 无法连接"),
                      data={"latencyMs": result.get("latencyMs")})
        return Response(ok(result))

    @action(detail=True, methods=["post"])
    def check(self, request, pk=None):
        """全量检测（异步 202 + 任务号，docs/api.html 异步接口）。"""
        server = Server.objects.filter(pk=pk).first()
        if not server:
            raise err(3002, "SERVER.NOT_FOUND", "服务器不存在")
        task = submit("SERVER_CHECK", f"服务器检测 {server.server_name}", params={"server_id": server.id},
                      trigger="manual", user=request.user, server_id=server.id, dedupe_keys=(("server_id", server.id),))
        return Response(ok({"taskId": task.id, "taskNo": task.task_no, "taskType": task.task_type}, "TASK.ACCEPTED"), status=202)


class CredentialViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {
        "list": "resource:server:view", "create": "resource:server:create",
        "update": "resource:server:update", "destroy": "resource:server:delete",
    }

    def list(self, request):
        items, total, page_no, page_size = paginate(request, SshCredential.objects.all().order_by("-id"))
        return Response(ok({"list": [res.credential_payload(c) for c in items],
                            "total": total, "page": page_no, "page_size": page_size}))

    def create(self, request):
        body = request.data or {}
        name = (body.get("credentialName") or "").strip()
        private_key = (body.get("privateKey") or "").strip()
        if not name or not private_key:
            raise ParamInvalid(message="凭证名称与私钥必填", errors=[
                {"field": "credentialName", "msgCode": "SYS.REQUIRED"},
                {"field": "privateKey", "msgCode": "SYS.REQUIRED"}])
        if "BEGIN" not in private_key:
            raise ParamInvalid(message="私钥需为 PEM 格式", errors=[{"field": "privateKey", "msgCode": "SYS.INVALID"}])
        if SshCredential.all_objects.filter(credential_name=name).exists():
            raise err(400, "SYS.DUPLICATE", "凭证名称已存在")
        keys = load_master_keys()
        kid = next(iter(keys))
        fingerprint = _public_key_fingerprint(private_key)
        cred = SshCredential(
            credential_name=name,
            key_type=body.get("keyType") or ("ed25519" if "BEGIN OPENSSH PRIVATE KEY" in private_key else "rsa"),
            private_key_ciphertext=private_key, private_key_version=kid,
            public_key_fingerprint=fingerprint,
            passphrase_ciphertext=body.get("passphrase") or "",
            remark=body.get("remark", ""),
        )
        fill_audit_user(cred, request.user.id)
        cred.save()                                  # SecretMixin：两步保存（先 INSERT 拿主键再加密 UPDATE）
        return Response(ok(res.credential_payload(cred)))

    def update(self, request, pk=None):
        cred = SshCredential.objects.filter(pk=pk).first()
        if not cred:
            raise err(404, "SYS.NOT_FOUND", "凭证不存在")
        body = request.data or {}
        if "credentialName" in body and body["credentialName"]:
            cred.credential_name = body["credentialName"]
        if "remark" in body:
            cred.remark = body["remark"]
        private_key = (body.get("privateKey") or "").strip()
        if private_key:                              # 留空表示不修改（docs/security.html）
            keys = load_master_keys()
            cred.private_key_ciphertext = private_key
            cred.private_key_version = next(iter(keys))
            cred.public_key_fingerprint = _public_key_fingerprint(private_key)
        if body.get("passphrase"):
            cred.passphrase_ciphertext = body["passphrase"]
        fill_audit_user(cred, request.user.id)
        cred.save()
        return Response(ok(res.credential_payload(cred)))

    def destroy(self, request, pk=None):
        cred = SshCredential.objects.filter(pk=pk).first()
        if not cred:
            raise err(404, "SYS.NOT_FOUND", "凭证不存在")
        res.credential_delete(cred, request.user.id)
        return Response(ok(None))


def _public_key_fingerprint(private_key_pem: str) -> str:
    """从私钥导出公钥指纹（SHA256:…，可安全展示）。"""
    import base64
    import hashlib
    import io as _io

    import paramiko

    for cls in (paramiko.Ed25519Key, paramiko.RSAKey, paramiko.ECDSAKey):
        try:
            key = cls.from_private_key(_io.StringIO(private_key_pem))
            raw = key.get_name() + " " + key.get_base64()
            digest = hashlib.sha256(base64.b64decode(key.get_base64())).digest()
            return "SHA256:" + base64.b64encode(digest).decode().rstrip("=") + f" ({len(raw)} chars)"
        except (paramiko.SSHException, ValueError):
            continue
    raise ParamInvalid(message="私钥格式无法识别", errors=[{"field": "privateKey", "msgCode": "SYS.INVALID"}])


class DomainViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {
        "list": "resource:domain:view", "create": "resource:domain:create",
        "update": "resource:domain:update", "destroy": "resource:domain:delete",
        "check": "resource:domain:check",
    }

    def list(self, request):
        qs = Domain.objects.all().order_by("-id")
        if server_id := request.query_params.get("server_id"):
            qs = qs.filter(server_id=server_id)
        if provider_id := request.query_params.get("dns_provider_id"):
            qs = qs.filter(dns_provider_id=provider_id)
        if q := request.query_params.get("search", "").strip():
            qs = qs.filter(domain_name__icontains=q)
        items, total, page_no, page_size = paginate(request, qs)
        return Response(ok({"list": [res.domain_payload(d) for d in items],
                            "total": total, "page": page_no, "page_size": page_size}))

    def create(self, request):
        from django.db.models import Q

        body = request.data or {}
        name = (body.get("domainName") or "").strip().lower()
        if not name or not res.DOMAIN_NAME_RE.match(name):
            raise ParamInvalid(message="域名格式非法", errors=[{"field": "domainName", "msgCode": "SYS.INVALID"}])
        if Domain.all_objects.filter(domain_name=name).exists():
            raise err(400, "SYS.DUPLICATE", "域名已存在")
        if not body.get("serverId") or not body.get("dnsProviderId"):
            raise ParamInvalid(message="必须选择服务器与 DNS 服务商", errors=[
                {"field": "serverId", "msgCode": "SYS.REQUIRED"},
                {"field": "dnsProviderId", "msgCode": "SYS.REQUIRED"}])
        provider = DnsProvider.objects.filter(id=body["dnsProviderId"]).first()
        if not provider or not name.endswith("." + provider.zone_name) and name != provider.zone_name:
            raise ParamInvalid(message="DNS 服务商须能管理该域名所在 Zone", errors=[{"field": "dnsProviderId", "msgCode": "SYS.INVALID"}])
        domain = Domain(domain_name=name, server_id=body["serverId"], dns_provider_id=provider.id,
                        status="ACTIVE", remark=body.get("remark", ""))
        fill_audit_user(domain, request.user.id)
        domain.save()
        return Response(ok(res.domain_payload(domain)))

    def update(self, request, pk=None):
        domain = Domain.objects.filter(pk=pk).first()
        if not domain:
            raise err(404, "SYS.NOT_FOUND", "域名不存在")
        body = request.data or {}
        if body.get("serverId"):
            domain.server_id = body["serverId"]
        if body.get("dnsProviderId"):
            domain.dns_provider_id = body["dnsProviderId"]
        if "status" in body:
            domain.status = body["status"]
        if "remark" in body:
            domain.remark = body["remark"]
        fill_audit_user(domain, request.user.id)
        domain.save()
        return Response(ok(res.domain_payload(domain)))

    def destroy(self, request, pk=None):
        domain = Domain.objects.filter(pk=pk).first()
        if not domain:
            raise err(404, "SYS.NOT_FOUND", "域名不存在")
        res.domain_delete(domain, request.user.id)
        return Response(ok(None))

    @action(detail=True, methods=["post"])
    def check(self, request, pk=None):
        """解析检测（202 + 任务号；真实 DNS 查询在阶段 2 dns 适配器接入）。"""
        domain = Domain.objects.filter(pk=pk).first()
        if not domain:
            raise err(404, "SYS.NOT_FOUND", "域名不存在")
        task = submit("DNS_CHECK", f"DNS 解析检测 {domain.domain_name}",
                      params={"domain_id": domain.id}, trigger="manual", user=request.user,
                      domain_id=domain.id, dedupe_keys=(("domain_id", domain.id),))
        return Response(ok({"taskId": task.id, "taskNo": task.task_no}, "TASK.ACCEPTED"), status=202)


class DnsProviderViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {
        "list": "resource:dnsProvider:view", "create": "resource:dnsProvider:create",
        "update": "resource:dnsProvider:update", "destroy": "resource:dnsProvider:delete",
        "test": "resource:dnsProvider:test", "rotate": "resource:dnsProvider:rotate",
    }

    def list(self, request):
        items, total, page_no, page_size = paginate(request, DnsProvider.objects.all().order_by("-id"))
        return Response(ok({"list": [res.provider_payload(p) for p in items],
                            "total": total, "page": page_no, "page_size": page_size}))

    @transaction.atomic
    def create(self, request):
        body = request.data or {}
        required = [("providerName", "名称"), ("providerType", "服务商类型"), ("zoneName", "DNS Zone"),
                    ("authType", "凭证类型"), ("credential", "凭证")]
        errors = [{"field": f, "msgCode": "SYS.REQUIRED"} for f, _ in required if not body.get(f)]
        if errors:
            raise ParamInvalid(message="必填字段缺失", errors=errors)
        keys = load_master_keys()
        p = DnsProvider(
            provider_name=body["providerName"], provider_type=body["providerType"],
            strategy=body.get("strategy") or "certbot_plugin",
            certbot_plugin=body.get("certbotPlugin", ""), zone_name=body["zoneName"].strip().lower(),
            auth_type=body["authType"], credential_ciphertext=json_dumps(body["credential"]),
            credential_version=next(iter(keys)),
            credential_expires_at=body.get("credentialExpiresAt") or None,
            propagation_seconds=int(body.get("propagationSeconds") or 60),
            api_base_url=body.get("apiBaseUrl", ""), status="ENABLED",
            credential_status="UNKNOWN", remark=body.get("remark", ""),
        )
        fill_audit_user(p, request.user.id)
        p.save()
        return Response(ok(res.provider_payload(p)))

    def update(self, request, pk=None):
        p = DnsProvider.objects.filter(pk=pk).first()
        if not p:
            raise err(404, "SYS.NOT_FOUND", "DNS 服务商不存在")
        body = request.data or {}
        for f in ("providerName", "providerType", "strategy", "certbotPlugin", "apiBaseUrl", "remark"):
            if f in body:
                setattr(p, {"certbotPlugin": "certbot_plugin", "apiBaseUrl": "api_base_url",
                            "providerName": "provider_name", "providerType": "provider_type"}.get(f, f), body[f])
        if "propagationSeconds" in body:
            p.propagation_seconds = int(body["propagationSeconds"] or 60)
        if "status" in body:
            p.status = body["status"]
        if body.get("credential"):                   # 留空表示不修改
            keys = load_master_keys()
            p.credential_ciphertext = json_dumps(body["credential"])
            p.credential_version = next(iter(keys))
            p.credential_status = "UNKNOWN"
        fill_audit_user(p, request.user.id)
        p.save()
        return Response(ok(res.provider_payload(p)))

    def destroy(self, request, pk=None):
        p = DnsProvider.objects.filter(pk=pk).first()
        if not p:
            raise err(404, "SYS.NOT_FOUND", "DNS 服务商不存在")
        res.provider_delete(p, request.user.id)
        return Response(ok(None))

    @action(detail=True, methods=["post"])
    def test(self, request, pk=None):
        """测试凭证（同步）：解密验证 → 状态回写（真实 Zone 拉取在阶段 2 dns 适配器接入）。"""
        p = DnsProvider.objects.filter(pk=pk).first()
        if not p:
            raise err(404, "SYS.NOT_FOUND", "DNS 服务商不存在")
        # 描述符已按 AAD 透明解密；解密失败会在读取时抛 ValueError
        try:
            payload = p.credential_ciphertext
        except ValueError as exc:
            res.provider_touch_status(p, "INVALID")
            raise err(409, "PROVIDER.CREDENTIAL_INVALID", f"凭证解密失败：{exc}")
        res.provider_touch_status(p, "VALID")
        return Response(ok({"status": "VALID", "fields": list(json_loads(payload).keys())},
                           "PROVIDER.CREDENTIAL_VALID"))

    @action(detail=True, methods=["post"])
    def rotate(self, request, pk=None):
        """轮换凭证（docs：二次确认由前端完成；旧密文立即失效）。"""
        p = DnsProvider.objects.filter(pk=pk).first()
        if not p:
            raise err(404, "SYS.NOT_FOUND", "DNS 服务商不存在")
        credential = (request.data or {}).get("credential")
        if not credential:
            raise ParamInvalid(message="新凭证必填", errors=[{"field": "credential", "msgCode": "SYS.REQUIRED"}])
        keys = load_master_keys()
        p.credential_ciphertext = json_dumps(credential)
        p.credential_version = next(iter(keys))
        p.credential_status = "UNKNOWN"
        p.credential_rotated_at = timezone_now()
        fill_audit_user(p, request.user.id)
        p.save()
        return Response(ok(res.provider_payload(p)))


# ------------------------------------------------------------------ 工具
def paginate(request, qs):
    from rest_framework.pagination import PageNumberPagination

    p = PageNumberPagination()
    p.page_size_query_param = "page_size"
    items = p.paginate_queryset(qs, request)
    return items, p.page.paginator.count, p.page.number, p.get_page_size(request)


def json_dumps(value) -> str:
    import json

    return json.dumps(value, ensure_ascii=False)


def json_loads(value: str):
    import json

    try:
        return json.loads(value)
    except Exception:  # noqa: BLE001
        return {}


def timezone_now():
    from django.utils import timezone

    return timezone.now()

