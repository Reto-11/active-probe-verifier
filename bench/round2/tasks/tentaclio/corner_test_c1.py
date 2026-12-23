from unittest import mock

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from paramiko import RSAKey

from tentaclio.clients import ftp_client


@pytest.fixture
def transport(monkeypatch):
    fake = mock.MagicMock()
    monkeypatch.setattr(ftp_client, 'Transport', mock.MagicMock(return_value=fake))
    monkeypatch.setattr(
        ftp_client.sftp_client.SFTPClient, 'from_transport', mock.MagicMock()
    )
    return fake


def test_s1_large_unprotected_rsa_key(tmp_path, transport):
    key = rsa.generate_private_key(public_exponent=65537, key_size=8192)
    expected_blob = RSAKey(key=key).asbytes()
    formats = [
        ('pem', serialization.PrivateFormat.TraditionalOpenSSL),
        ('openssh', serialization.PrivateFormat.OpenSSH),
    ]
    for name, fmt in formats:
        data = key.private_bytes(
            serialization.Encoding.PEM, fmt, serialization.NoEncryption()
        )
        assert len(data) > 4096
        key_file = tmp_path / ('key_' + name)
        key_file.write_bytes(data)
        transport.auth_publickey.reset_mock()
        with ftp_client.SFTPClient(
            'sftp://user@localhost/f.txt', private_key_path=str(key_file)
        ):
            pass
        username, used_key = transport.auth_publickey.call_args[0]
        assert username == 'user'
        assert isinstance(used_key, RSAKey)
        assert used_key.get_bits() == 8192
        assert used_key.asbytes() == expected_blob
