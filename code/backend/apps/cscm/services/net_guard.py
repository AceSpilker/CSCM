"""出站地址校验（docs/security.html SSRF）：“获取指纹”与健康检查只允许连接已登记的服务器地址；
私网 / 回环 / 链路本地地址默认拒绝，管理网段通过 sys_config 的 security.allow_cidrs 放行（逗号分隔 CIDR）。"""
import ipaddress
import socket

from apps.common.exceptions import BizError

CONFIG_KEY = "security.allow_cidrs"


def allowed_networks() -> list:
    from apps.system.models import Config

    raw = Config.objects.filter(key=CONFIG_KEY).values_list("value", flat=True).first() or ""
    nets = []
    for part in raw.replace("；", ",").replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            nets.append(ipaddress.ip_network(part, strict=False))
        except ValueError:
            continue
    return nets


def resolve_host(host: str) -> list:
    """解析主机名全部地址；无法解析抛 SERVER.UNREACHABLE。"""
    try:
        return sorted({info[4][0] for info in socket.getaddrinfo(host, None)})
    except socket.gaierror as exc:
        raise BizError(1001, "SERVER.UNREACHABLE", f"主机 {host} 无法解析") from exc


def check_outbound(host: str) -> list:
    """校验出站目标：返回解析到的地址列表；任一地址非公网且不在放行网段 → 1001 SECURITY.SSRF_BLOCKED。"""
    nets = allowed_networks()
    ips = resolve_host(host)
    for ip in ips:
        addr = ipaddress.ip_address(ip)
        if addr.is_global:
            continue
        if any(addr in net for net in nets):
            continue
        raise BizError(1001, "SECURITY.SSRF_BLOCKED",
                       f"目标地址 {ip} 属于内网 / 回环地址，默认拒绝连接；如为管理网段请在系统配置 security.allow_cidrs 中放行")
    return ips
