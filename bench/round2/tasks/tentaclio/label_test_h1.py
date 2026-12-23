from unittest import mock

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from tentaclio.clients import ftp_client


def test_s1_ec_pem_key_with_parameters_block(tmp_path, monkeypatch):
    fake = mock.MagicMock()
    monkeypatch.setattr(ftp_client, 'Transport', mock.MagicMock(return_value=fake))
    monkeypatch.setattr(ftp_client.sftp_client.SFTPClient, 'from_transport', mock.MagicMock())
    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption(),
    )
    params = b'-----BEGIN EC PARAMETERS-----\nBggqhkjOPQMBBw==\n-----END EC PARAMETERS-----\n'
    path = tmp_path / 'key'
    path.write_bytes(params + pem)
    with ftp_client.SFTPClient('sftp://user@localhost/f.txt', private_key_path=str(path)):
        pass
    username, used = fake.auth_publickey.call_args[0]
    expected = key.public_key().public_bytes(
        serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH
    ).split()[1].decode('ascii')
    assert username == 'user'
    assert used.get_base64() == expected
