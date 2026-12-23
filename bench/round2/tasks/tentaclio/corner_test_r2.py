import base64
import struct
from unittest import mock

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

from tentaclio.clients import ftp_client


def _s(data):
    return struct.pack('>I', len(data)) + data


def test_s1_openssh_ed25519_non_ascii_comment(tmp_path, monkeypatch):
    fake = mock.MagicMock()
    monkeypatch.setattr(ftp_client, 'Transport', mock.MagicMock(return_value=fake))
    monkeypatch.setattr(
        ftp_client.sftp_client.SFTPClient, 'from_transport', mock.MagicMock()
    )

    seed = bytes(range(32))
    key = ed25519.Ed25519PrivateKey.from_private_bytes(seed)
    raw_public = key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    public = _s(b'ssh-ed25519') + _s(raw_public)
    comment = 'jos\u00e9'.encode('utf-8')
    private = b'\x01\x02\x03\x04' * 2 + public + _s(seed + raw_public) + _s(comment)
    # Already a multiple of the block size, so ssh-keygen adds no padding.
    assert len(private) % 8 == 0
    blob = (
        b'openssh-key-v1\x00'
        + _s(b'none')
        + _s(b'none')
        + _s(b'')
        + struct.pack('>I', 1)
        + _s(public)
        + _s(private)
    )
    text = base64.b64encode(blob).decode('ascii')
    lines = [text[i:i + 70] for i in range(0, len(text), 70)]
    pem = '\n'.join(
        ['-----BEGIN OPENSSH PRIVATE KEY-----']
        + lines
        + ['-----END OPENSSH PRIVATE KEY-----', '']
    )
    # The file is a valid key.
    serialization.load_ssh_private_key(pem.encode('ascii'), password=None)

    key_file = tmp_path / 'key'
    key_file.write_text(pem)
    with ftp_client.SFTPClient(
        'sftp://user@localhost/f.txt', private_key_path=str(key_file)
    ):
        pass
    username, used_key = fake.auth_publickey.call_args[0]
    assert username == 'user'
    assert used_key.asbytes() == public
