from unittest import mock

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from paramiko import ECDSAKey, RSAKey

from tentaclio.clients import exceptions, ftp_client


@pytest.fixture
def transport(monkeypatch):
    fake = mock.MagicMock()
    monkeypatch.setattr(ftp_client, 'Transport', mock.MagicMock(return_value=fake))
    monkeypatch.setattr(
        ftp_client.sftp_client.SFTPClient, 'from_transport', mock.MagicMock()
    )
    return fake


@pytest.mark.parametrize('kind,expected', [('rsa', RSAKey), ('ecdsa', ECDSAKey)])
def test_openssh_format_key(kind, expected, tmp_path, transport):
    if kind == 'rsa':
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    else:
        key = ec.generate_private_key(ec.SECP256R1())
    key_file = tmp_path / 'key'
    key_file.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.OpenSSH,
            serialization.NoEncryption(),
        )
    )
    with ftp_client.SFTPClient('sftp://user@localhost/f.txt', private_key_path=str(key_file)):
        pass
    username, used_key = transport.auth_publickey.call_args[0]
    assert username == 'user'
    assert isinstance(used_key, expected)


def test_malformed_key(tmp_path, transport):
    key_file = tmp_path / 'key'
    key_file.write_text('-----BEGIN BOGUS PRIVATE KEY-----\nabc\n')
    client = ftp_client.SFTPClient('sftp://user@localhost/f.txt', private_key_path=str(key_file))
    with pytest.raises(exceptions.FTPError):
        with client:
            pass
