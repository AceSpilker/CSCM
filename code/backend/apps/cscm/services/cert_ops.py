"""证书操作用例（docs/api.html 证书）：手动部署的前置校验与任务提交，供证书接口与部署记录「重新部署」共用。"""
from apps.cscm.errors import SERVER_OFFLINE, STATUS_INVALID, err
from apps.cscm.models import Certificate, Deployment, Server
from apps.cscm.tasks.framework import submit
from apps.cscm.views_common import require_confirm


def deploy_certificate(c: Certificate, body: dict, user, *, skip_confirm: bool = False):
    """手动部署：状态 / 服务器校验 → 二次确认 → 投递 CERT_DEPLOY（202 由调用方包装）。"""
    from apps.cscm.services.certbot import lineage_dir
    from apps.cscm.services.deploy import _combined_checksum

    if c.status != "ACTIVE":
        raise err(*STATUS_INVALID, message="仅有效（ACTIVE）证书可部署")
    server = Server.objects.filter(pk=c.server_id).first()
    if server_ids := body.get("server_ids") or body.get("serverIds"):
        if [int(x) for x in server_ids] != [c.server_id]:
            from apps.common.exceptions import ParamInvalid

            raise ParamInvalid(message="V2.0 一张证书只绑定一台目标服务器",
                               errors=[{"field": "server_ids", "msgCode": "CERT.DOMAIN_NOT_SAME_SERVER"}])
    if not server or server.status == "DISABLED":
        raise err(*STATUS_INVALID, message="目标服务器已禁用或不存在，不向该服务器下发部署")
    if server.status == "ERROR":
        raise err(*STATUS_INVALID, message=f"服务器处于 ERROR 状态（{server.error_message or 'Host Key 指纹异常'}），停止部署直到人工重新确认")
    if server.ssh_status == "OFFLINE":
        raise err(*SERVER_OFFLINE)
    if not skip_confirm:
        require_confirm(body)
    if not (lineage_dir(c.lineage_name) / "fullchain.pem").exists():
        raise err(404, "SYS.NOT_FOUND", "lineage 文件缺失（中央服务器 Certbot 目录）")
    _combined_checksum(c.lineage_name)   # 顺带验证私钥可读
    return submit("CERT_DEPLOY", f"部署证书 {c.certificate_name}",
                  params={"certificateId": c.id, "reason": str(body.get("reason") or "")[:200]}, trigger="manual", user=user,
                  certificate_id=c.id, server_id=c.server_id,
                  dedupe_keys=(("certificate_id", c.id),))


def deploy_preview(c: Certificate) -> dict:
    """{preview:true}：同步返回受影响的部署与"将被替换的当前版本"。"""
    from apps.cscm.views_cert import cert_payload
    from apps.cscm.views_deploy import deployment_payload

    server = Server.objects.filter(pk=c.server_id).first()
    current = Deployment.objects.filter(certificate_id=c.id, deploy_status="SUCCESS").order_by("-id").first()
    return {"certificate": cert_payload(c, server=server), "server": {"id": server.id, "name": server.server_name} if server else None,
            "currentVersion": current.release_version if current else None,
            "affectedDeployments": [deployment_payload(d) for d in
                                    Deployment.objects.filter(certificate_id=c.id, deploy_status__in=("RUNNING", "PENDING"))]}


def refresh_after_renew(c: Certificate, *, trigger: str = "hook", deploy: bool | None = None) -> dict:
    """续期成功后的元数据回写（docs/workflows Deploy Hook）：重新解析 lineage → 更新序列号 / 指纹 / 有效期 →
    auto_deploy 开启时创建 CERT_DEPLOY（trigger=hook）。返回解析出的证书元数据。"""
    from apps.cscm.services.certbot import lineage_dir
    from apps.cscm.services.x509 import parse_pem
    from django.utils import timezone

    meta = parse_pem((lineage_dir(c.lineage_name) / "cert.pem").read_text())
    c.not_before, c.not_after = meta["not_before"], meta["not_after"]
    c.serial_number, c.fingerprint_sha256 = meta["serial"], meta["fingerprint"]
    c.key_type, c.signature_algorithm = meta.get("key_type", c.key_type), meta.get("signature_algorithm", c.signature_algorithm)
    c.issuer = meta.get("issuer") or c.issuer
    c.last_renew_time = timezone.now()
    c.status, c.error_message = "ACTIVE", ""
    c.save(update_fields=["not_before", "not_after", "serial_number", "fingerprint_sha256", "key_type", "signature_algorithm",
                          "issuer", "last_renew_time", "status", "error_message", "update_time"])
    if (deploy if deploy is not None else c.auto_deploy) and c.status == "ACTIVE":
        try:
            submit("CERT_DEPLOY", f"续期后自动部署 {c.certificate_name}", params={"certificateId": c.id}, trigger=trigger,
                   certificate_id=c.id, server_id=c.server_id, dedupe_keys=(("certificate_id", c.id),))
        except Exception:  # noqa: BLE001 已有进行中的部署任务 → 跳过，不影响续期结果
            pass
    return meta
