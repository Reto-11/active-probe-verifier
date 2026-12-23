import base64
import struct
from unittest import mock

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from tentaclio.clients import ftp_client


def _s(data):
    return struct.pack('>I', len(data)) + data


def test_s1_openssh_ecdsa_empty_comment_without_padding(tmp_path, monkeypatch):
    fake = mock.MagicMock()
    monkeypatch.setattr(ftp_client, 'Transport', mock.MagicMock(return_value=fake))
    monkeypatch.setattr(
        ftp_client.sftp_client.SFTPClient, 'from_transport', mock.MagicMock()
    )

    # A 32 byte scalar with the high bit clear, as about half of P-256 keys have.
    scalar = b'\x11' * 32
    key = ec.derive_private_key(int.from_bytes(scalar, 'big'), ec.SECP256R1())
    point = key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    public = _s(b'ecdsa-sha2-nistp256') + _s(b'nistp256') + _s(point)
    private = b'\x01\x02\x03\x04' * 2 + public + _s(scalar) + _s(b'')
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
