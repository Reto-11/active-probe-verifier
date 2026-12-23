import base64
import struct
from unittest import mock

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

from tentaclio.clients import ftp_client


def _s(b):
    return struct.pack('>I', len(b)) + b


@pytest.fixture
def transport(monkeypatch):
    fake = mock.MagicMock()
    monkeypatch.setattr(ftp_client, 'Transport', mock.MagicMock(return_value=fake))
    monkeypatch.setattr(
        ftp_client.sftp_client.SFTPClient, 'from_transport', mock.MagicMock()
    )
    return fake


def test_s1_ed25519_openssh_key_with_aligned_non_ascii_comment(tmp_path, transport):
    sk = ed25519.Ed25519PrivateKey.generate()
    raw = serialization.Encoding.Raw
    seed = sk.private_bytes(raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    pub = sk.public_key().public_bytes(raw, serialization.PublicFormat.Raw)
    pubblob = _s(b'ssh-ed25519') + _s(pub)
    comment = 'jos\u00e9'.encode('utf-8')
    priv = (
        struct.pack('>II', 0x1A2B3C4D, 0x1A2B3C4D)
        + _s(b'ssh-ed25519')
        + _s(pub)
        + _s(seed + pub)
        + _s(comment)
    )
    # Already a multiple of the block size, so OpenSSH writes no padding.
    assert len(priv) % 8 == 0
    blob = (
        b'openssh-key-v1\x00'
        + _s(b'none')
        + _s(b'none')
        + _s(b'')
        + struct.pack('>I', 1)
        + _s(pubblob)
        + _s(priv)
    )
    b64 = base64.b64encode(blob).decode('ascii')
    text = (
        '-----BEGIN OPENSSH PRIVATE KEY-----\n'
        + '\n'.join(b64[i:i + 70] for i in range(0, len(b64), 70))
        + '\n-----END OPENSSH PRIVATE KEY-----\n'
    )
    key_file = tmp_path / 'id_ed25519'
    key_file.write_text(text)

    with ftp_client.SFTPClient('sftp://user@localhost/f.txt', private_key_path=str(key_file)):
        pass

    call = transport.auth_publickey.call_args
    assert call is not None
    username, used_key = call[0]
    assert username == 'user'
    assert used_key.get_base64() == base64.b64encode(pubblob).decode('ascii')
    assert used_key.can_sign()
