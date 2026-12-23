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

@pytest.mark.parametrize('kind,fmt', COMBOS, ids=IDS)
def test_s1_unprotected_key_logs_in(kind, fmt, tmp_path, transport):
    path = _write(tmp_path, 'key', _key_bytes(kind, fmt))
    _connect(private_key_path=path)
    _assert_logged_in_with(transport, kind)


def test_s1_key_path_from_url_query(tmp_path, transport):
    for kind, fmt in COMBOS:
        transport.auth_publickey.reset_mock()
        path = _write(tmp_path, 'key_%s_%s' % (kind, fmt), _key_bytes(kind, fmt))
        _connect(URL + '?private_key_path=' + path)
        _assert_logged_in_with(transport, kind)


def test_s1_successive_clients_use_their_own_keys(tmp_path, transport):
    order = [('rsa', 'pem'), ('ed25519', 'openssh'), ('ec384', 'openssh'), ('rsa', 'openssh'), ('ec521', 'pem')]
    for kind, fmt in order:
        transport.auth_publickey.reset_mock()
        path = _write(tmp_path, 'k_%s_%s' % (kind, fmt), _key_bytes(kind, fmt))
        _connect(private_key_path=path)
        _assert_logged_in_with(transport, kind)


# S2: protected keys

@pytest.mark.parametrize('kind,fmt', COMBOS, ids=IDS)
def test_s2_protected_key_non_ascii_password_argument(kind, fmt, tmp_path, transport):
    data = _key_bytes(kind, fmt, NON_ASCII_PASSWORD.encode('utf-8'))
    path = _write(tmp_path, 'key', data)
    _connect(private_key_path=path, private_key_password=NON_ASCII_PASSWORD)
    _assert_logged_in_with(transport, kind)


def test_s2_protected_key_path_and_password_in_url_query(tmp_path, transport):
    for kind, fmt in COMBOS:
        transport.auth_publickey.reset_mock()
        data = _key_bytes(kind, fmt, STD_PASSWORD.encode('utf-8'))
        path = _write(tmp_path, 'key_%s_%s' % (kind, fmt), data)
        _connect(URL + '?private_key_path=' + path + '&private_key_password=' + STD_PASSWORD)
        _assert_logged_in_with(transport, kind)


def test_s2_path_argument_password_in_url_query(tmp_path, transport):
    for kind, fmt in [('rsa', 'pem'), ('ed25519', 'openssh'), ('ec256', 'openssh')]:
        transport.auth_publickey.reset_mock()
        data = _key_bytes(kind, fmt, STD_PASSWORD.encode('utf-8'))
        path = _write(tmp_path, 'key_%s_%s' % (kind, fmt), data)
        _connect(URL + '?private_key_password=' + STD_PASSWORD, private_key_path=path)
        _assert_logged_in_with(transport, kind)


def test_s2_path_in_url_query_password_argument(tmp_path, transport):
    for kind, fmt in [('rsa', 'openssh'), ('ec521', 'pem'), ('ed25519', 'openssh')]:
        transport.auth_publickey.reset_mock()
        data = _key_bytes(kind, fmt, NON_ASCII_PASSWORD.encode('utf-8'))
        path = _write(tmp_path, 'key_%s_%s' % (kind, fmt), data)
        _connect(URL + '?private_key_path=' + path, private_key_password=NON_ASCII_PASSWORD)
        _assert_logged_in_with(transport, kind)


# S3: password given for unprotected key

def test_s3_password_argument_with_unprotected_key_is_harmless(tmp_path, transport):
    for kind, fmt in COMBOS:
        transport.auth_publickey.reset_mock()
        path = _write(tmp_path, 'key_%s_%s' % (kind, fmt), _key_bytes(kind, fmt))
        _connect(private_key_path=path, private_key_password=NON_ASCII_PASSWORD)
        _assert_logged_in_with(transport, kind)


def test_s3_password_in_url_query_with_unprotected_key_is_harmless(tmp_path, transport):
    for kind, fmt in COMBOS:
        transport.auth_publickey.reset_mock()
        path = _write(tmp_path, 'key_%s_%s' % (kind, fmt), _key_bytes(kind, fmt))
        _connect(URL + '?private_key_path=' + path + '&private_key_password=' + STD_PASSWORD)
        _assert_logged_in_with(transport, kind)


# S4: unusable files

def test_s4_empty_file(tmp_path, transport):
    _assert_ftp_error(private_key_path=_write(tmp_path, 'key', b''))


def test_s4_plain_text_file(tmp_path, transport):
    _assert_ftp_error(private_key_path=_write(tmp_path, 'key', 'hello world\nthis is not a key\n'))


def test_s4_binary_non_utf8_file(tmp_path, transport):
    _assert_ftp_error(private_key_path=_write(tmp_path, 'key', bytes(range(256)) * 4))


def test_s4_openssh_header_with_garbage_body(tmp_path, transport):
    text = '-----BEGIN OPENSSH PRIVATE KEY-----\nAAAAbm9uc2Vuc2U=\n-----END OPENSSH PRIVATE KEY-----\n'
    _assert_ftp_error(private_key_path=_write(tmp_path, 'key', text))


def test_s4_rsa_header_without_body(tmp_path, transport):
    text = '-----BEGIN RSA PRIVATE KEY-----\n-----END RSA PRIVATE KEY-----\n'
    _assert_ftp_error(private_key_path=_write(tmp_path, 'key', text))


def test_s4_public_key_file(tmp_path, transport):
    pub = _key('rsa').public_key().public_bytes(
        serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH
    )
    _assert_ftp_error(private_key_path=_write(tmp_path, 'key.pub', pub + b' me@host\n'))


def test_s4_x25519_key(tmp_path, transport):
    data = x25519.X25519PrivateKey.generate().private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    _assert_ftp_error(private_key_path=_write(tmp_path, 'key', data))
    _assert_ftp_error(private_key_path=_write(tmp_path, 'key2', data), private_key_password=STD_PASSWORD)




# S5: wrong or missing password

def test_s5_wrong_password(tmp_path, transport):
    for kind, fmt in COMBOS:
        data = _key_bytes(kind, fmt, STD_PASSWORD.encode('utf-8'))
        path = _write(tmp_path, 'key_%s_%s' % (kind, fmt), data)
        _assert_ftp_error(private_key_path=path, private_key_password='wrong-Pass-43')


def test_s5_missing_password(tmp_path, transport):
    for kind, fmt in COMBOS:
        data = _key_bytes(kind, fmt, STD_PASSWORD.encode('utf-8'))
        path = _write(tmp_path, 'key_%s_%s' % (kind, fmt), data)
        _assert_ftp_error(private_key_path=path)


def test_s5_password_is_taken_as_utf8_not_latin1(tmp_path, transport):
    password = 'pässwörd'
    data = _key_bytes('rsa', 'openssh', password.encode('latin-1'))
    path = _write(tmp_path, 'key', data)
    _assert_ftp_error(private_key_path=path, private_key_password=password)


# S6: unchanged behaviour

def test_s6_missing_key_path_argument_raises_file_not_found(tmp_path, transport):
    client = ftp_client.SFTPClient(URL, private_key_path=str(tmp_path / 'does_not_exist'))
    with pytest.raises(FileNotFoundError):
        with client:
            pass


def test_s6_missing_key_path_in_url_query_raises_file_not_found(tmp_path, transport):
    client = ftp_client.SFTPClient(
        URL + '?private_key_path=' + str(tmp_path / 'does_not_exist') + '&private_key_password=' + STD_PASSWORD
    )
    with pytest.raises(FileNotFoundError):
        with client:
            pass


def test_s6_username_password_login_without_key(transport):
    _connect('sftp://user:secretpw@localhost/f.txt')
    transport.auth_password.assert_called_once()
    args, kwargs = transport.auth_password.call_args
    username = args[0] if len(args) > 0 else kwargs.get('username')
    password = args[1] if len(args) > 1 else kwargs.get('password')
    assert username == 'user'
    assert password == 'secretpw'
    transport.auth_publickey.assert_not_called()


def test_s6_neither_key_nor_password_raises_ftp_error(transport):
    _assert_ftp_error('sftp://user@localhost/f.txt')
