"""资源管理接口（docs/api.html 服务器与 SSH 凭证 / 域名与 DNS 服务商）。

约定：DELETE 一律逻辑删除；测试连接同步返回（modules：测试连接（同步）），
全量检测类返回 202 + 任务号；凭证字段永不回显明文（留空表示不修改）。
"""
import logging
from datetime import datetime, timedelta

from django.db import transaction
from django.utils.timezone import make_aware
from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.common.crypto import SecretBox, load_master_keys
from apps.common.exceptions import BizError, ParamInvalid
from apps.common.models import fill_audit_user
from apps.common.permissions import RbacPermission
from apps.common.response import ok, lt
from apps.cscm.errors import err
from apps.cscm.models import Certificate, CertificateDomain, Domain, DnsProvider, SshCredential, Server
from apps.cscm.services import resource as res
from apps.cscm.services.ssh import check_server
from apps.cscm.tasks.framework import accepted, submit, task_payload

DT = "%Y-%m-%d %H:%M:%S"
logger = logging.getLogger("apps.cscm")


class ServerViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {
        "list": "resource:server:view", "retrieve": "resource:server:view",
        "create": "resource:server:create", "update": "resource:server:update",
        "destroy": "resource:server:delete", "test": "resource:server:test",
        "check": "resource:server:check", "related": "resource:server:view",
        "fetch_host_key": "resource:server:create", "toggle": "resource:server:update",
        "nginx_check": "resource:server:check",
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
        from django.db.models import Max

        counts = {"ALL": Server.objects.count(), "ONLINE": Server.objects.filter(ssh_status="ONLINE").count(),
                  "OFFLINE": Server.objects.filter(ssh_status="OFFLINE").count(), "DISABLED": Server.objects.filter(status="DISABLED").count()}
        last_full = Server.objects.filter(status="ENABLED").aggregate(t=Max("last_check_time"))["t"]
        return Response(ok({"list": [res.server_payload(s, counts=_related_counts(items)) for s in items],
                            "total": total, "page": page_no, "page_size": page_size,
                            "counts": counts, "lastFullCheck": lt(last_full).strftime("%H:%M") if last_full else None}))

    def retrieve(self, request, pk=None):
        server = Server.objects.filter(pk=pk).first()
        if not server:
            raise err(404, "SYS.NOT_FOUND", "服务器不存在")
        return Response(ok(res.server_payload(server, counts=_related_counts([server]))))

    @action(detail=True, methods=["get"], url_path="related")
    def related(self, request, pk=None):
        """详情页关联数据（原型 /servers/:id 标签页）：关联域名 / 证书 / 部署历史 / 检测记录。"""
        from apps.cscm.models import Certificate, CertificateDomain, Deployment, SslTask

        server = Server.objects.filter(pk=pk).first()
        if not server:
            raise err(404, "SYS.NOT_FOUND", "服务器不存在")
        domains = list(Domain.objects.filter(server_id=server.id).order_by("domain_name"))
        providers = {p.id: p for p in DnsProvider.objects.filter(id__in=[d.dns_provider_id for d in domains])}
        certs = list(Certificate.objects.filter(server_id=server.id).order_by("primary_domain"))
        cert_domain_n = {c.id: CertificateDomain.objects.filter(certificate_id=c.id).count() for c in certs}
        deps = list(Deployment.all_objects.filter(server_id=server.id).order_by("-id")[:50])
        dep_certs = {c.id: c for c in Certificate.all_objects.filter(id__in=[d.certificate_id for d in deps])}
        tasks = list(SslTask.objects.filter(server_id=server.id).order_by("-id")[:50])
        return Response(ok({
            "domains": [{"id": d.id, "domainName": d.domain_name, "providerName": providers[d.dns_provider_id].provider_name if d.dns_provider_id in providers else "—",
                         "recordType": "TXT", "recordValue": "_acme-challenge." + d.domain_name, "dnsStatus": getattr(d, "dns_status", None) or "PENDING"} for d in domains],
            "certs": [{"id": c.id, "certificateName": c.certificate_name, "primaryDomain": c.primary_domain, "sanCount": max(cert_domain_n[c.id] - 1, 0),
                       "notAfter": lt(c.not_after).strftime("%Y-%m-%d") if c.not_after else None, "expiryLevel": c.expiry_level or "PENDING",
                       "autoDeploy": c.auto_deploy} for c in certs],
            "deployments": [{"id": d.id, "deployNo": d.deploy_no, "certName": dep_certs[d.certificate_id].certificate_name if d.certificate_id in dep_certs else "—",
                             "version": d.release_version, "deployStatus": d.deploy_status, "nginxCheck": d.nginx_check_status or "—",
                             "healthCheck": d.health_check_status or "—",
                             "deployTime": lt(d.deploy_time).strftime("%Y-%m-%d %H:%M") if d.deploy_time else None} for d in deps],
            "tasks": [task_payload(t) for t in tasks if t.task_type in ("SERVER_CHECK", "NGINX_CHECK", "CERT_DEPLOY", "CERT_ROLLBACK")],
        }))

    @action(detail=False, methods=["post"], url_path="fetch_host_key")
    def fetch_host_key(self, request):
        """获取 Host Key 指纹（首次连接 TOFU）：仅建立传输层读取公钥，不认证、不执行命令；指纹须经管理员核对后保存。"""
        import base64
        import hashlib

        import paramiko

        body = request.data or {}
        host = (body.get("host") or "").strip()
        if not host:
            raise ParamInvalid(message="请先填写主机地址", errors=[{"field": "host", "msgCode": "SYS.REQUIRED"}])
        port = int(body.get("sshPort") or 22)
        if not 1 <= port <= 65535:
            raise ParamInvalid(message="端口须在 1～65535", errors=[{"field": "sshPort", "msgCode": "SYS.INVALID"}])
        # SSRF 防护（docs/security.html）：只允许连接已登记 / 可登记的服务器地址，内网与回环默认拒绝
        from apps.cscm.services.net_guard import check_outbound

        check_outbound(host)
        timeout = int(_cfg("ssh.connect_timeout", "10"))
        sock = None
        try:
            sock = __import__("socket").create_connection((host, port), timeout=timeout)
            transport = paramiko.Transport(sock)
            transport.start_client(timeout=timeout)
            key = transport.get_remote_server_key()
            fp = "SHA256:" + base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip("=")
            return Response(ok({"fingerprint": fp, "keyType": key.get_name(), "host": host, "port": port}))
        except Exception as e:  # noqa: BLE001
            raise err(1001, "SERVER.UNREACHABLE", f"无法获取 Host Key：{e}")
        finally:
            try:
                sock and sock.close()
            except Exception:  # noqa: BLE001
                pass

    @action(detail=True, methods=["post"], url_path="nginx_check")
    def nginx_check(self, request, pk=None):
        """Nginx 检测（异步 202 + 任务号）。"""
        server = Server.objects.filter(pk=pk).first()
        if not server:
            raise err(404, "SYS.NOT_FOUND", "服务器不存在")
        task = submit("NGINX_CHECK", f"Nginx 检测 {server.server_name}", params={"server_id": server.id},
                      trigger="manual", user=request.user, server_id=server.id, dedupe_keys=(("server_id", server.id),))
        return accepted(task)

    @action(detail=True, methods=["post"])
    def toggle(self, request, pk=None):
        """启用 / 禁用（禁用后不向该服务器下发部署任务）。"""
        server = Server.objects.filter(pk=pk).first()
        if not server:
            raise err(404, "SYS.NOT_FOUND", "服务器不存在")
        from apps.cscm.views_common import require_confirm

        if server.status == "ERROR":
            # ERROR（指纹异常）只能通过"重新确认指纹"或显式确认恢复，避免一键忽略安全告警
            require_confirm(request.data or {})
            server.status, server.error_message = "ENABLED", ""
            from apps.cscm.services.alerts import resolve_alerts

            resolve_alerts("HOST_KEY_MISMATCH", "server", server.id)
        else:
            server.status = "ENABLED" if server.status == "DISABLED" else "DISABLED"
        fill_audit_user(server, request.user.id)
        server.save(update_fields=["status", "error_message", "update_by", "update_time"])
        return Response(ok({"id": server.id, "status": server.status}))

    def create(self, request):
        body = request.data or {}
        required = [("serverName", "服务器名称"), ("host", "地址"), ("sshUsername", "SSH 用户"),
                    ("hostKeyFingerprint", "Host Key 指纹")]
        errors = [{"field": f, "msgCode": "SYS.REQUIRED"} for f, _label in required if not body.get(f)]
        if not body.get("credentialId") and not (body.get("privateKey") or "").strip():
            errors.append({"field": "privateKey", "msgCode": "SYS.REQUIRED", "msg": "请粘贴 SSH 私钥或选择已有凭证"})
        if errors:
            raise ParamInvalid(message="必填字段缺失", errors=errors)
        if Server.all_objects.filter(server_name=body["serverName"]).exists():
            raise err(1001, "SYS.DUPLICATE", "服务器名称已存在")
        if body.get("credentialId"):
            cred = SshCredential.objects.filter(id=body["credentialId"]).first()
            if not cred:
                raise ParamInvalid(message="SSH 凭证不存在", errors=[{"field": "credentialId", "msgCode": "SYS.INVALID"}])
        else:
            # 原型表单：私钥直接粘贴在服务器表单内，自动生成凭证 deploy_<名称>_<类型>
            cred = _create_credential(request, {
                "credentialName": f"deploy_{body['serverName']}", "privateKey": body["privateKey"],
                "passphrase": body.get("passphrase") or "", "remark": f"服务器 {body['serverName']} 自动创建",
            })
        fp = body["hostKeyFingerprint"].strip()
        if not fp.startswith("SHA256:") and not fp.startswith("ssh-"):
            raise ParamInvalid(message="指纹格式非法", errors=[{"field": "hostKeyFingerprint", "msgCode": "SYS.INVALID"}])
        server = Server(
            server_name=body["serverName"], host=body["host"],
            ssh_port=int(body.get("sshPort") or 22), ssh_username=body["sshUsername"],
            credential_id=cred.id, host_key_fingerprint=fp,
            host_key_type=body.get("hostKeyType") or ("ssh-ed25519" if fp.startswith("SHA256:") else "ssh-rsa"),
            os_type=body.get("osType", "ubuntu"), remark=body.get("remark", ""),
            nginx_path=body.get("nginxPath") or "/usr/sbin/nginx",
            nginx_reload_method=body.get("nginxReloadMethod") or "signal",
            ssl_base_path=body.get("sslBasePath") or "/etc/nginx/ssl",
        )
        fill_audit_user(server, request.user.id)
        server.save()
        return Response(ok(res.server_payload(server)))

    def partial_update(self, request, pk=None):
        return self.update(request, pk)      # PATCH 与 PUT 等价（docs/api.html：PATCH 可改开关 / 备注）

    def update(self, request, pk=None):
        server = Server.objects.filter(pk=pk).first()
        if not server:
            raise err(404, "SYS.NOT_FOUND", "服务器不存在")
        body = request.data or {}
        # 驼峰入参 → 模型字段：此前直接 setattr(驼峰名) 会设置任意属性而静默丢字段（sslBasePath 等）
        _SERVER_FIELD_MAP = {"sshUsername": "ssh_username", "osType": "os_type",
                             "nginxPath": "nginx_path", "nginxReloadMethod": "nginx_reload_method",
                             "sslBasePath": "ssl_base_path", "httpsPort": "https_port"}
        for f in ("host", "sshUsername", "osType", "remark", "nginxPath", "nginxReloadMethod", "sslBasePath", "httpsPort"):
            if f in body:
                setattr(server, _SERVER_FIELD_MAP.get(f, f), body[f])
        if "sshPort" in body:
            server.ssh_port = int(body["sshPort"] or 22)
        if "httpsPort" in body:
            server.https_port = int(body["httpsPort"] or 443)
        if "status" in body:
            server.status = body["status"]
        if "credentialId" in body and body["credentialId"]:
            server.credential_id = body["credentialId"]
        if (body.get("privateKey") or "").strip():      # 更换私钥：生成新凭证并切换引用
            cred = _create_credential(request, {
                "credentialName": f"deploy_{server.server_name}", "privateKey": body["privateKey"],
                "passphrase": body.get("passphrase") or "", "remark": f"服务器 {server.server_name} 更换私钥",
            })
            server.credential_id = cred.id
        if "hostKeyFingerprint" in body and body["hostKeyFingerprint"]:
            fp = body["hostKeyFingerprint"].strip()
            if not fp.startswith("SHA256:") and not fp.startswith("ssh-"):
                raise ParamInvalid(message="指纹格式非法", errors=[{"field": "hostKeyFingerprint", "msgCode": "SYS.INVALID"}])
            if fp != server.host_key_fingerprint:
                # 修改已登记指纹属高风险操作（docs/security.html）：confirm + 二次输入新指纹 + 审计
                from apps.cscm.views_common import require_confirm

                require_confirm(body)
                if (body.get("fingerprintConfirm") or "").strip() != fp:
                    raise ParamInvalid(message="请再次输入新的 Host Key 指纹以确认",
                                       errors=[{"field": "fingerprintConfirm", "msgCode": "SYS.INVALID"}])
                old = server.host_key_fingerprint
                server.host_key_fingerprint = fp
                server.status, server.error_message = "ENABLED", ""      # 人工重新确认指纹后解除 ERROR
                from apps.cscm.services.alerts import resolve_alerts

                resolve_alerts("HOST_KEY_MISMATCH", "server", server.id)
                logger.warning("HOST KEY CHANGED server=%s id=%s by=%s old=%s new=%s", server.server_name, server.id,
                               getattr(request.user, "username", "?"), old, fp)
        if body.get("hostKeyType"):
            server.host_key_type = body["hostKeyType"]
        fill_audit_user(server, request.user.id)
        server.save()
        return Response(ok(res.server_payload(server)))

    def destroy(self, request, pk=None):
        """删除服务器（高风险，docs/security.html）：二次确认 + 关联检查（3010）+ 逻辑删除。"""
        from apps.cscm.views_common import require_confirm

        server = Server.objects.filter(pk=pk).first()
        if not server:
            raise err(404, "SYS.NOT_FOUND", "服务器不存在")
        require_confirm(request.data or {})
        res.server_delete(server, request.user.id)
        return Response(ok(None))

    @action(detail=True, methods=["post"])
    def test(self, request, pk=None):
        """测试连接（同步，docs/modules.html）：SSH 连接 + Host Key 严格校验。"""
        server = Server.objects.filter(pk=pk).first()
        if not server:
            raise err(404, "SYS.NOT_FOUND", "服务器不存在")
        result = check_server(server)
        if result.get("ssh") != "ONLINE":
            raise err(1001, "SERVER.UNREACHABLE", result.get("error", "SSH 无法连接"),
                      data={"latencyMs": result.get("latencyMs")})
        return Response(ok(result))

    @action(detail=True, methods=["post"])
    def check(self, request, pk=None):
        """全量检测（异步 202 + 任务号，docs/api.html 异步接口）。"""
        server = Server.objects.filter(pk=pk).first()
        if not server:
            raise err(404, "SYS.NOT_FOUND", "服务器不存在")
        task = submit("SERVER_CHECK", f"服务器检测 {server.server_name}", params={"server_id": server.id},
                      trigger="manual", user=request.user, server_id=server.id, dedupe_keys=(("server_id", server.id),))
        return accepted(task)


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
            raise err(1001, "SYS.DUPLICATE", "凭证名称已存在")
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

    def partial_update(self, request, pk=None):
        return self.update(request, pk)      # PATCH 与 PUT 等价（docs/api.html：PATCH 可改开关 / 备注）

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
        """域名列表（原型 /domains）：标签 全部 / 解析正常 / 解析异常 / 已覆盖证书 + 服务商筛选。"""
        from django.db.models import Q

        from apps.cscm.views_common import tab_counts

        base = Domain.objects.all()
        qs = base.order_by("-id")
        qp = request.query_params
        if qp.get("server_id"):
            qs = qs.filter(server_id=qp["server_id"])
        if qp.get("dns_provider_id"):
            qs = qs.filter(dns_provider_id=qp["dns_provider_id"])
        tab = qp.get("tab", "ALL")
        if tab == "OK":
            qs = qs.filter(dns_check_status__in=("OK", "CNAME"))
        elif tab == "WARN":
            qs = qs.filter(dns_check_status__in=("WARN", "PENDING", "FAIL", "UNKNOWN"))
        elif tab == "COVERED":
            qs = qs.filter(id__in=CertificateDomain.objects.values_list("domain_id", flat=True))
        if q := qp.get("search", "").strip():
            qs = qs.filter(Q(domain_name__icontains=q) | Q(record_value__icontains=q) | Q(remark__icontains=q))
        items, total, page_no, page_size = paginate(request, qs)
        # 批量补充：所属服务器 / 服务商 / 覆盖证书
        servers = {x.id: x for x in Server.all_objects.filter(id__in=[d.server_id for d in items])}
        providers = {x.id: x for x in DnsProvider.all_objects.filter(id__in=[d.dns_provider_id for d in items])}
        covered = {cd.domain_id: cd.certificate_id for cd in CertificateDomain.objects.filter(domain_id__in=[d.id for d in items])}
        certs = {c.id: c for c in Certificate.all_objects.filter(id__in=list(covered.values()))}
        counts = tab_counts(base, "dns_check_status", ["OK", "WARN", "PENDING", "CNAME", "FAIL", "UNKNOWN"])
        counts = {"ALL": counts["ALL"],
                  "OK": counts["OK"] + counts["CNAME"],
                  "WARN": counts["WARN"] + counts["PENDING"] + counts["FAIL"] + counts["UNKNOWN"],
                  "COVERED": CertificateDomain.objects.filter(domain_id__in=list(base.values_list("id", flat=True)[:5000])).distinct().count()}
        return Response(ok({"list": [res.domain_payload(d, server=servers.get(d.server_id), provider=providers.get(d.dns_provider_id),
                                                   cert=certs.get(covered.get(d.id))) for d in items],
                            "total": total, "page": page_no, "page_size": page_size, "counts": counts}))

    def create(self, request):
        from django.db.models import Q

        body = request.data or {}
        name = (body.get("domainName") or "").strip().lower()
        if not name or not res.DOMAIN_NAME_RE.match(name):
            raise ParamInvalid(message="域名格式非法", errors=[{"field": "domainName", "msgCode": "SYS.INVALID"}])
        if Domain.all_objects.filter(domain_name=name).exists():
            raise err(1001, "SYS.DUPLICATE", "域名已存在")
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

    def partial_update(self, request, pk=None):
        return self.update(request, pk)      # PATCH 与 PUT 等价（docs/api.html：PATCH 可改开关 / 备注）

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
        return accepted(task)


class DnsProviderViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RbacPermission]
    rbac_permissions = {
        "list": "resource:dnsProvider:view", "create": "resource:dnsProvider:create",
        "update": "resource:dnsProvider:update", "destroy": "resource:dnsProvider:delete",
        "test": "resource:dnsProvider:test", "rotate": "resource:dnsProvider:rotate",
        "types": "resource:dnsProvider:view", "test_domain": "resource:dnsProvider:test",
    }

    @action(detail=False, methods=["get"], url_path="types")
    def types(self, request):
        """后端适配器注册表（docs/api.html dns-providers/types/）：code、名称、策略、认证方式、所需凭证字段。"""
        from apps.cscm.services.dns_adapters import adapters_registry

        return Response(ok(adapters_registry()))

    @action(detail=True, methods=["post"], url_path="test-domain")
    def test_domain(self, request, pk=None):
        """校验某域名是否位于该服务商的 Zone（供申请向导使用）；不匹配返回 3012 DNS.ZONE_NOT_MATCHED。"""
        from apps.cscm.errors import DNS_ZONE_NOT_MATCHED
        from apps.cscm.services.dns_adapters import zone_covers

        p = DnsProvider.objects.filter(pk=pk).first()
        if not p:
            raise err(404, "SYS.NOT_FOUND", "DNS 服务商不存在")
        domain = res.normalize_domain((request.data or {}).get("domain") or "")
        if not domain:
            raise ParamInvalid(message="请提供域名", errors=[{"field": "domain", "msgCode": "SYS.REQUIRED"}])
        if not zone_covers(p.zone_name, domain):
            raise err(*DNS_ZONE_NOT_MATCHED, data={"domain": domain, "zone": p.zone_name})
        return Response(ok({"domain": domain, "zone": p.zone_name, "matched": True}))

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

    def partial_update(self, request, pk=None):
        return self.update(request, pk)      # PATCH 与 PUT 等价（docs/api.html：PATCH 可改开关 / 备注）

    def update(self, request, pk=None):
        p = DnsProvider.objects.filter(pk=pk).first()
        if not p:
            raise err(404, "SYS.NOT_FOUND", "DNS 服务商不存在")
        body = request.data or {}
        for f in ("providerName", "providerType", "zoneName", "strategy", "certbotPlugin", "apiBaseUrl", "remark"):
            if f in body:
                setattr(p, {"certbotPlugin": "certbot_plugin", "apiBaseUrl": "api_base_url",
                            "providerName": "provider_name", "providerType": "provider_type"}.get(f, f), body[f])
        if "zoneName" in body and body["zoneName"]:
            p.zone_name = str(body["zoneName"]).strip().lower().rstrip(".")
        if "propagationSeconds" in body:
            p.propagation_seconds = int(body["propagationSeconds"] or 60)
        if "credentialExpiresAt" in body:        # 凭证有效期可编辑（留空=长期）
            from datetime import datetime, timedelta

            from django.utils.timezone import make_aware

            raw = str(body.get("credentialExpiresAt") or "").strip()
            if raw:
                p.credential_expires_at = make_aware(datetime.strptime(raw[:10], "%Y-%m-%d") + timedelta(hours=23, minutes=59, seconds=59))
            else:
                p.credential_expires_at = None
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
        """删除服务商（高风险，docs/security.html）：二次确认 + 关联域名检查（3010）+ 逻辑删除。"""
        from apps.cscm.views_common import require_confirm

        p = DnsProvider.objects.filter(pk=pk).first()
        if not p:
            raise err(404, "SYS.NOT_FOUND", "DNS 服务商不存在")
        require_confirm(request.data or {})
        res.provider_delete(p, request.user.id)
        return Response(ok(None))

    @action(detail=True, methods=["post"])
    def test(self, request, pk=None):
        """测试凭证（同步，docs/modules.html 四步）：解密 → 读取 Zone → 权限检查 → 创建并删除探测 TXT；失败 3011。"""
        from apps.cscm.errors import DNS_CREDENTIAL_INVALID
        from apps.cscm.services.dns_adapters import test_credentials

        p = DnsProvider.objects.filter(pk=pk).first()
        if not p:
            raise err(404, "SYS.NOT_FOUND", "DNS 服务商不存在")
        # 描述符已按 AAD 透明解密；解密失败会在读取时抛 ValueError
        try:
            payload = p.credential_ciphertext
            cred = json_loads(payload)
        except ValueError as exc:
            res.provider_touch_status(p, "INVALID")
            raise err(*DNS_CREDENTIAL_INVALID, message=f"凭证解密失败：{exc}",
                      data={"steps": [{"step": "decrypt", "ok": False, "detail": "密文无法解密（可能被篡改或主密钥不匹配）"}]})
        result = test_credentials(p.provider_type, cred, p.zone_name, api_base=p.api_base_url)
        res.provider_touch_status(p, "VALID" if result["ok"] else "INVALID")
        if not result["ok"]:
            raise err(*DNS_CREDENTIAL_INVALID, data=result)
        return Response(ok({"status": "VALID", "mode": result["mode"], "steps": result["steps"]}, "PROVIDER.CREDENTIAL_VALID"))

    @action(detail=True, methods=["post"])
    def rotate(self, request, pk=None):
        """轮换凭证（docs/modules.html）：二次确认 → 用新凭证执行测试 → 通过才替换（旧密文作废）并记审计；失败保留旧凭证。"""
        from apps.cscm.errors import DNS_CREDENTIAL_INVALID
        from apps.cscm.services.dns_adapters import test_credentials
        from apps.cscm.views_common import require_confirm

        p = DnsProvider.objects.filter(pk=pk).first()
        if not p:
            raise err(404, "SYS.NOT_FOUND", "DNS 服务商不存在")
        body = request.data or {}
        credential = body.get("credential")
        if not credential:
            raise ParamInvalid(message="新凭证必填", errors=[{"field": "credential", "msgCode": "SYS.REQUIRED"}])
        require_confirm(body)
        result = test_credentials(p.provider_type, credential, p.zone_name, api_base=p.api_base_url)
        if not result["ok"]:
            # 新凭证不可用：保留旧凭证
            raise err(*DNS_CREDENTIAL_INVALID, message="新凭证测试未通过，已保留旧凭证", data=result)
        expires_at = None
        if body.get("credentialExpiresAt"):
            try:
                day = datetime.strptime(str(body["credentialExpiresAt"])[:10], "%Y-%m-%d")
            except ValueError as exc:
                raise ParamInvalid(message="凭证有效期格式应为 YYYY-MM-DD", errors=[{"field": "credentialExpiresAt", "msgCode": "SYS.INVALID"}]) from exc
            # 有效期按「当天结束」计算，避免当日 00:00 即被判为过期
            expires_at = make_aware(day + timedelta(hours=23, minutes=59, seconds=59))
        if expires_at and expires_at < timezone_now():
            raise ParamInvalid(message="凭证有效期不能早于今天", errors=[{"field": "credentialExpiresAt", "msgCode": "SYS.INVALID"}])
        keys = load_master_keys()
        p.credential_ciphertext = json_dumps(credential)
        p.credential_version = next(iter(keys))
        p.credential_status = "VALID"
        p.credential_rotated_at = timezone_now()
        p.credential_expires_at = expires_at
        if p.status == "EXPIRED":
            p.status = "ENABLED"   # 过期状态由凭证到期推导，轮换后恢复
        p.last_check_time = p.credential_rotated_at
        fill_audit_user(p, request.user.id)
        p.save()
        logger.warning("DNS CREDENTIAL ROTATED provider=%s id=%s by=%s mode=%s", p.provider_name, p.id,
                       getattr(request.user, "username", "?"), result["mode"])
        return Response(ok(res.provider_payload(p), "PROVIDER.CREDENTIAL_ROTATED"))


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



def _cfg(key: str, default: str = "") -> str:
    from apps.system.models import Config

    c = Config.objects.filter(key=key).first()
    return (c.value if c and c.value else default)


def _related_counts(servers) -> dict:
    """批量统计每台服务器的域名 / 证书数（避免列表逐行查询）。"""
    from collections import Counter

    from apps.cscm.models import Certificate, Domain

    ids = [s.id for s in servers]
    dn = Counter(Domain.objects.filter(server_id__in=ids).values_list("server_id", flat=True))
    cn = Counter(Certificate.objects.filter(server_id__in=ids).exclude(status="ARCHIVED").values_list("server_id", flat=True))
    return {"domain": dn, "cert": cn}


def _create_credential(request, body: dict) -> SshCredential:
    """服务器表单内联私钥 → 自动创建凭证（与 CredentialViewSet.create 同规则）。"""
    name = (body.get("credentialName") or "").strip()
    private_key = (body.get("privateKey") or "").strip()
    if "BEGIN" not in private_key:
        raise ParamInvalid(message="私钥需为 PEM 格式", errors=[{"field": "privateKey", "msgCode": "SYS.INVALID"}])
    if SshCredential.all_objects.filter(credential_name=name).exists():
        i = 2
        while SshCredential.all_objects.filter(credential_name=f"{name}_{i}").exists():
            i += 1
        name = f"{name}_{i}"
    keys = load_master_keys()
    cred = SshCredential(
        credential_name=name,
        key_type="ed25519" if "BEGIN OPENSSH PRIVATE KEY" in private_key or "BEGIN EC PRIVATE KEY" in private_key else "rsa",
        private_key_ciphertext=private_key, private_key_version=next(iter(keys)),
        public_key_fingerprint=_public_key_fingerprint(private_key),
        passphrase_ciphertext=body.get("passphrase") or "", remark=body.get("remark", ""),
    )
    fill_audit_user(cred, request.user.id)
    cred.save()
    return cred
