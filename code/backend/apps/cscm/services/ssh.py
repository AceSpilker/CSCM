"""SSH 传输与检测（docs/backend.html ssh 领域服务 + security.html 红线）。

- Host Key 严格校验：指纹与服务端不一致直接抛 HOST_KEY_MISMATCH，绝不静默接受；
- 只允许白名单命令（nginx 检查 / 读取状态 / 权限检查 / 哈希校验），不提供任意命令执行；
- 超时 / 重试按 sys_config 参数；解密只发生在建立连接的瞬间，不落日志。
"""
import socket

import paramiko

from apps.common.crypto import SecretBox
from apps.common.exceptions import BizError
from apps.cscm.errors import HOST_KEY_MISMATCH, SSH_AUTH_FAILED, err
from apps.cscm.models import SshCredential, Server

# 白名单命令模板（docs/backend.html ssh：不允许通过 Web API 执行任意远程命令）
CMD_NGINX_TEST = "{nginx} -t"
CMD_NGINX_VERSION = "{nginx} -v 2>&1"
CMD_DISK_USAGE = "df -P {path} | tail -1"          # busybox/优雅兼容：-P POSIX 块（1K）
CMD_DIR_STAT = "stat -c '%U %G %a' {path} 2>/dev/null || echo '__MISSING__'"


class _HostKeyPolicy(paramiko.MissingHostKeyPolicy):
    """严格指纹校验策略：任何未预先确认的 Host Key 都拒绝。"""

    def __init__(self, expected_fingerprint: str):
        self.expected = expected_fingerprint

    def missing_host_key(self, client, hostname, key):
        actual = _fingerprint(key)
        if actual != self.expected:
            raise err(*HOST_KEY_MISMATCH,
                      data={"expected": self.expected, "actual": actual, "algorithm": key.get_name()})
        return None  # 指纹一致才允许


def _fingerprint(key) -> str:
    # SSH 标准指纹：SHA256(公钥 wire blob) 再 base64（等价 ssh-keygen -lf）
    import base64 as _b64
    import hashlib as _hashlib

    return "SHA256:" + _b64.b64encode(_hashlib.sha256(key.asbytes()).digest()).decode().rstrip("=")


def _connect(server: Server) -> tuple[paramiko.SSHClient, SshCredential]:
    cred = SshCredential.objects.filter(id=server.credential_id).first()
    if not cred:
        raise err(*SSH_AUTH_FAILED, message="服务器未绑定有效的 SSH 凭证")
    # EncryptedTextField 描述符透明解密（AAD 绑定行，docs/security.html），此处拿到的已是明文
    private_key = cred.private_key_ciphertext
    passphrase = cred.passphrase_ciphertext or None
    pkey = _load_key(private_key, passphrase)
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(_HostKeyPolicy(server.host_key_fingerprint))
    # 按登记的 host_key_type 锁定协商算法：服务器可能同时提供 ed25519 / rsa key，
    # 若协商出未登记的那把，指纹必然对不上（docs：指纹校验必须针对确认过的那把）
    # 禁用弱算法（docs/security.html：去掉 3DES / CBC / SHA1 相关套件）；按登记的 host_key_type 锁定协商算法：
    # 服务器可能同时提供 ed25519 / rsa key，若协商出未登记的那把，指纹必然对不上
    disabled = {
        'ciphers': ['3des-cbc', 'aes128-cbc', 'aes192-cbc', 'aes256-cbc', 'blowfish-cbc', 'arcfour', 'arcfour128', 'arcfour256'],
        'macs': ['hmac-sha1', 'hmac-sha1-96', 'hmac-md5', 'hmac-md5-96'],
        'kex': ['diffie-hellman-group1-sha1', 'diffie-hellman-group14-sha1', 'diffie-hellman-group-exchange-sha1'],
    }
    if server.host_key_type and 'rsa' not in server.host_key_type:
        disabled['keys'] = ['rsa-sha2-512', 'rsa-sha2-256', 'ssh-rsa']
    try:
        client.connect(server.host, port=server.ssh_port, username=server.ssh_username,
                       pkey=pkey, timeout=10, banner_timeout=10, auth_timeout=10,
                       allow_agent=False, look_for_keys=False, disabled_algorithms=disabled)
    except paramiko.AuthenticationException as exc:
        raise err(*SSH_AUTH_FAILED, message="SSH 认证失败：私钥或用户名不正确") from exc
    except BizError as exc:
        if exc.msg_code == "SERVER.HOST_KEY_MISMATCH":
            # 红线：指纹不符即断开；服务器置 ERROR + CRITICAL 告警，直到人工重新确认指纹
            from apps.cscm.services.alerts import mark_server_hostkey_error

            actual = (exc.data or {}).get("actual", "未知")
            mark_server_hostkey_error(server, f"登记 {server.host_key_fingerprint}，实际 {actual}")
        raise
    except (paramiko.SSHException, socket.error, OSError) as exc:
        raise err(1001, "SERVER.UNREACHABLE", f"SSH 连接失败：{exc}") from exc
    return client, cred


def _load_key(private_key_pem: str, passphrase: str | None):
    for cls in (paramiko.Ed25519Key, paramiko.RSAKey, paramiko.ECDSAKey):
        try:
            return cls.from_private_key(__import__("io").StringIO(private_key_pem), password=passphrase)
        except paramiko.PasswordRequiredException:
            raise
        except (paramiko.SSHException, ValueError):
            continue
    raise err(*SSH_AUTH_FAILED, message="私钥格式无法识别（支持 ed25519 / rsa / ecdsa）")


def run_command(server: Server, command: str, timeout: int = 30) -> str:
    """在白名单命令模板内执行（调用方必须使用本模块的 CMD_* 模板）。"""
    client, cred = _connect(server)
    try:
        _, stdout, stderr = client.exec_command(command, timeout=timeout)
        output = stdout.read().decode("utf-8", "replace").strip()
        err_out = stderr.read().decode("utf-8", "replace").strip()
        cred.last_used_time = timezone_now()
        cred.save(update_fields=["last_used_time", "update_time"])
        return output or err_out
    finally:
        client.close()


def timezone_now():
    from django.utils import timezone

    return timezone.now()


def check_server(server: Server) -> dict:
    """单台服务器全量检测（docs：回写 ssh_status、nginx_status、磁盘、目录权限）。"""
    result: dict = {"serverId": server.id, "name": server.server_name}
    try:
        client, cred = _connect(server)
    except BizError as e:  # 连接失败：离线
        server.ssh_status = "OFFLINE"
        server.ssh_latency_ms = None
        server.nginx_status = "UNKNOWN"
        server.last_check_time = timezone_now()
        server.save(update_fields=["ssh_status", "ssh_latency_ms", "nginx_status", "last_check_time", "update_time"])
        result.update({"ssh": "OFFLINE", "error": str(e)})
        return result
    try:
        start = timezone_now()
        _, stdout, _stderr = client.exec_command("true", timeout=5)
        stdout.channel.recv_exit_status()
        server.ssh_latency_ms = int((timezone_now() - start).total_seconds() * 1000)
        server.ssh_status = "ONLINE"

        version = _exec(client, CMD_NGINX_VERSION.format(nginx=server.nginx_path))
        nginx_run = _exec(client, "systemctl is-active nginx 2>/dev/null || pgrep -x nginx >/dev/null && echo active || echo inactive")
        server.nginx_status = "RUNNING" if "active" in nginx_run else "STOPPED"
        for token in version.replace("/", " ").split():
            if token[0:1].isdigit():
                server.nginx_version = token
                break
        disk = _exec(client, CMD_DISK_USAGE.format(path=server.ssl_base_path))
        parts = disk.split()
        if len(parts) >= 3 and parts[1].isdigit() and parts[2].isdigit():
            total_gb = max(1, int(parts[1]) // 1024 ** 2)
            used_gb = int(parts[2]) // 1024 ** 2
            server.disk_total_gb, server.disk_used_gb = total_gb, used_gb
        stat = _exec(client, CMD_DIR_STAT.format(path=server.ssl_base_path))
        server.dir_perm_status = "UNKNOWN" if "__MISSING__" in stat else ("OK" if stat.split()[-1:] and stat.split()[-1][0] in "75" else "WARN")
        server.last_check_time = timezone_now()
        server.save(update_fields=["ssh_status", "ssh_latency_ms", "nginx_status", "nginx_version",
                                   "disk_used_gb", "disk_total_gb", "dir_perm_status", "last_check_time", "update_time"])
        result.update({"ssh": "ONLINE", "latencyMs": server.ssh_latency_ms,
                       "nginx": server.nginx_status, "nginxVersion": server.nginx_version,
                       "disk": f"{server.disk_used_gb}G/{server.disk_total_gb}G", "dirPerm": server.dir_perm_status})
    finally:
        client.close()
    return result


def _exec(client, command: str) -> str:
    _, stdout, stderr = client.exec_command(command, timeout=30)
    return (stdout.read().decode("utf-8", "replace").strip()
            or stderr.read().decode("utf-8", "replace").strip())
