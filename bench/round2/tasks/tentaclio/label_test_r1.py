import functools
from unittest import mock

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa, x25519
from paramiko import PKey

from tentaclio.clients import exceptions, ftp_client

URL = 'sftp://user@localhost/f.txt'

COMBOS = [
    ('rsa', 'pem'),
    ('rsa', 'openssh'),
    ('ec256', 'pem'),
    ('ec256', 'openssh'),
    ('ec384', 'pem'),
    ('ec384', 'openssh'),
    ('ec521', 'pem'),
    ('ec521', 'openssh'),
    ('ed25519', 'openssh'),
]
IDS = ['%s-%s' % c for c in COMBOS]

STD_PASSWORD = 'right-Pass-42'
NON_ASCII_PASSWORD = 'pässwörd-€-日本語'


@functools.lru_cache(maxsize=None)
def _key(kind):
    if kind == 'rsa':
        return rsa.generate_private_key(public_exponent=65537, key_size=2048)
    if kind == 'ec256':
        return ec.generate_private_key(ec.SECP256R1())
    if kind == 'ec384':
        return ec.generate_private_key(ec.SECP384R1())
    if kind == 'ec521':
        return ec.generate_private_key(ec.SECP521R1())
    if kind == 'ed25519':
        return ed25519.Ed25519PrivateKey.generate()
    raise AssertionError(kind)


@functools.lru_cache(maxsize=None)
def _key_bytes(kind, fmt, password=None):
    if password is None:
        enc = serialization.NoEncryption()
    else:
        enc = serialization.BestAvailableEncryption(password)
    if fmt == 'pem':
        pf = serialization.PrivateFormat.TraditionalOpenSSL
    else:
        pf = serialization.PrivateFormat.OpenSSH
    return _key(kind).private_bytes(serialization.Encoding.PEM, pf, enc)


def _expected_blob(kind):
    pub = _key(kind).public_key().public_bytes(
        serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH
    )
    return pub.split()[1].decode('ascii')


def _write(tmp_path, name, data):
    p = tmp_path / name
    if isinstance(data, str):
        data = data.encode('utf-8')
    p.write_bytes(data)
    return str(p)


@pytest.fixture
def transport(monkeypatch):
    fake = mock.MagicMock()
    monkeypatch.setattr(ftp_client, 'Transport', mock.MagicMock(return_value=fake))
    monkeypatch.setattr(
        ftp_client.sftp_client.SFTPClient, 'from_transport', mock.MagicMock()
    )
    return fake


def _used_key(transport):
    call = transport.auth_publickey.call_args
    assert call is not None, 'auth_publickey was not called'
    args, kwargs = call
    username = args[0] if len(args) > 0 else kwargs.get('username')
    key = args[1] if len(args) > 1 else kwargs.get('key')
    return username, key


def _assert_logged_in_with(transport, kind):
    username, key = _used_key(transport)
    assert username == 'user'
    assert isinstance(key, PKey)
    assert key.get_base64() == _expected_blob(kind)
    assert key.can_sign()


def _connect(url=URL, **kwargs):
    client = ftp_client.SFTPClient(url, **kwargs)
    with client:
        pass


def _assert_ftp_error(url=URL, **kwargs):
    client = ftp_client.SFTPClient(url, **kwargs)
    with pytest.raises(exceptions.FTPError):
        with client:
            pass


# S1: unprotected keys







# S2: protected keys









# S3: password given for unprotected key





# S4: unusable files















def test_s4_ecdsa_key_on_unsupported_curve(tmp_path, transport):
    data = ec.generate_private_key(ec.SECP256K1()).private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption(),
    )
    _assert_ftp_error(private_key_path=_write(tmp_path, 'key', data))


# S5: wrong or missing password







# S6: unchanged behaviour
