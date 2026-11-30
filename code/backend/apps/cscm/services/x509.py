"""x509 解析（docs/backend.html x509 领域服务）：证书元数据提取，私钥永不读取。"""
import base64
import hashlib

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization


def parse_pem(pem: str) -> dict:
    cert = x509.load_pem_x509_certificate(pem.encode())
    cn = ""
    try:
        cn_attrs = cert.subject.get_attributes_for_oid(x509.NameOID.COMMON_NAME)
        cn = cn_attrs[0].value if cn_attrs else ""
    except Exception:  # noqa: BLE001
        cn = ""
    try:
        sans = list(cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.DNSName))
    except Exception:  # noqa: BLE001
        sans = []
    der = cert.public_bytes(serialization.Encoding.DER)
    return {
        "subject_cn": cn,
        "primary_domain": cn or (sans[0] if sans else ""),
        "domains": sans,
        "issuer": cert.issuer.rfc4514_string().split(",")[0].replace("CN=", ""),
        "serial": format(cert.serial_number, "x"),
        "fingerprint": hashlib.sha256(der).hexdigest(),
        "not_before": cert.not_valid_before_utc,
        "not_after": cert.not_valid_after_utc,
        "key_type": _key_type(cert.public_key()),
        "signature_algorithm": _signature_algorithm(cert),
    }


_SIG_NAMES = {
    "ecdsa-with-SHA256": "ECDSA with SHA-256", "ecdsa-with-SHA384": "ECDSA with SHA-384", "ecdsa-with-SHA512": "ECDSA with SHA-512",
    "sha256WithRSAEncryption": "RSA with SHA-256", "sha384WithRSAEncryption": "RSA with SHA-384", "sha512WithRSAEncryption": "RSA with SHA-512",
    "RSASSA-PSS": "RSA-PSS", "ed25519": "Ed25519", "dsa-with-SHA256": "DSA with SHA-256",
}


def _signature_algorithm(cert) -> str:
    """签名算法取自证书自身（signatureAlgorithmOID），不再按密钥类型推断。"""
    try:
        raw = cert.signature_algorithm_oid._name or ""
    except Exception:  # noqa: BLE001
        raw = ""
    return _SIG_NAMES.get(raw, raw or "UNKNOWN")


def _key_type(public_key) -> str:
    from cryptography.hazmat.primitives.asymmetric import ec, rsa

    if isinstance(public_key, ec.EllipticCurvePublicKey):
        return f"ECDSA {public_key.curve.name.upper()}"
    if isinstance(public_key, rsa.RSAPublicKey):
        return f"RSA {public_key.key_size}"
    return "UNKNOWN"
