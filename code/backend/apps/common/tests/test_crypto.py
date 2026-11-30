"""加密单元测试（docs/security.html EncryptedTextField：AES-GCM、AAD 绑定行与列、多版本 kid）。"""
import pytest
from apps.common.crypto import SecretBox, _CIPHER_PREFIX
from apps.common.tests.keysetup import ensure_test_master_key


class TestCrypto:
    @classmethod
    def setup_class(cls):
        ensure_test_master_key()

    def test_roundtrip_and_format(self):
        token = SecretBox.encrypt("hello", aad="t:f:1")
        assert token.startswith(_CIPHER_PREFIX + "k1:")
        assert SecretBox.decrypt(token, aad="t:f:1") == "hello"

    def test_aad_mismatch_fails(self):
        token = SecretBox.encrypt("hello", aad="t:f:1")
        with pytest.raises(ValueError):
            SecretBox.decrypt(token, aad="t:f:2")      # 挪到别的行
        with pytest.raises(ValueError):
            SecretBox.decrypt(token, aad="t:g:1")      # 挪到别的列

    def test_tamper_fails(self):
        token = SecretBox.encrypt("hello", aad="t:f:1")
        kid, nonce, ct = token[len(_CIPHER_PREFIX):].split(":")
        tampered = _CIPHER_PREFIX + ":".join([kid, nonce, ("A" if ct[0] != "A" else "B") + ct[1:]])
        with pytest.raises(ValueError):
            SecretBox.decrypt(tampered, aad="t:f:1")

    def test_unknown_kid_fails(self):
        with pytest.raises(ValueError):
            SecretBox.decrypt(_CIPHER_PREFIX + "kX:AAAA:AAAA", aad="t:f:1")


@pytest.mark.django_db
class TestEncryptedField:
    """EncryptedTextField + SecretMixin 两步保存：库里是密文、属性读明文、挪行不可解密（真实模型 SshCredential）。"""

    @classmethod
    def setup_class(cls):
        ensure_test_master_key()

    def test_field_stores_ciphertext_and_reads_plaintext(self):
        from apps.cscm.models import SshCredential

        a = SshCredential.objects.create(credential_name="t-a", key_type="ed25519", private_key_version="k1",
                                         private_key_ciphertext="-----BEGIN OPENSSH PRIVATE KEY-----\nAAA\n-----END OPENSSH PRIVATE KEY-----",
                                         public_key_fingerprint="SHA256:aaa")
        b = SshCredential.objects.create(credential_name="t-b", key_type="ed25519", private_key_version="k1",
                                         private_key_ciphertext="other", public_key_fingerprint="SHA256:bbb")
        raw = SshCredential.all_objects.values_list("private_key_ciphertext", flat=True).get(id=a.id)
        assert raw.startswith(_CIPHER_PREFIX + "k1:") and "BEGIN" not in raw
        assert SshCredential.all_objects.get(id=a.id).private_key_ciphertext.startswith("-----BEGIN")
        # 把 a 行的密文挪到 b 行：AAD 绑定主键，解密直接失败
        SshCredential.all_objects.filter(id=b.id).update(private_key_ciphertext=raw)
        with pytest.raises(ValueError):
            SshCredential.all_objects.get(id=b.id).private_key_ciphertext
