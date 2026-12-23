import base64
import functools
import socket
import threading

import paramiko
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa, x25519

from tentaclio.clients import exceptions
from tentaclio.clients.ftp_client import SFTPClient

USER = 'tester'
LOGIN_PASSWORD = 'letmein'
SECRET = 'secret'

PEM = serialization.PrivateFormat.TraditionalOpenSSL
OPENSSH = serialization.PrivateFormat.OpenSSH
PKCS8 = serialization.PrivateFormat.PKCS8


@functools.lru_cache(maxsize=None)
def make_key(kind):
    if kind == 'rsa':
        return rsa.generate_private_key(public_exponent=65537, key_size=2048)
    if kind == 'p256':
        return ec.generate_private_key(ec.SECP256R1())
    if kind == 'p384':
        return ec.generate_private_key(ec.SECP384R1())
    if kind == 'p521':
        return ec.generate_private_key(ec.SECP521R1())
    if kind == 'ed25519':
        return ed25519.Ed25519PrivateKey.generate()
    raise AssertionError(kind)


def key_bytes(key, fmt, password=None):
    if password is None:
        encryption = serialization.NoEncryption()
    else:
        encryption = serialization.BestAvailableEncryption(password.encode('utf-8'))
    return key.private_bytes(serialization.Encoding.PEM, fmt, encryption)


def public_blob(key):
    line = key.public_key().public_bytes(
        serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH
    )
    return base64.b64decode(line.split()[1])


class Policy(paramiko.ServerInterface):
    def __init__(self, owner):
        self.owner = owner

    def get_allowed_auths(self, username):
        return 'publickey,password'

    def check_auth_publickey(self, username, key):
        if username == USER and key.asbytes() == self.owner.authorized:
            self.owner.accepted.append('publickey')
            return paramiko.AUTH_SUCCESSFUL
        return paramiko.AUTH_FAILED

    def check_auth_password(self, username, password):
        if username == USER and password == LOGIN_PASSWORD:
            self.owner.accepted.append('password')
            return paramiko.AUTH_SUCCESSFUL
        return paramiko.AUTH_FAILED

    def check_channel_request(self, kind, chanid):
        return paramiko.OPEN_SUCCEEDED


class LoopbackServer:
    def __init__(self):
        self.authorized = None
        self.accepted = []
        self.transports = []
        self.host_key = paramiko.ECDSAKey.generate()
        self.stopping = threading.Event()
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.bind(('127.0.0.1', 0))
        self.listener.listen(5)
        self.listener.settimeout(0.05)
        self.port = self.listener.getsockname()[1]
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self):
        while not self.stopping.is_set():
            try:
                sock, _ = self.listener.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            transport = paramiko.Transport(sock)
            self.transports.append(transport)
            transport.add_server_key(self.host_key)
            transport.set_subsystem_handler(
                'sftp', paramiko.SFTPServer, paramiko.SFTPServerInterface
            )
            transport.start_server(event=threading.Event(), server=Policy(self))

    def url(self, userinfo=USER, query=''):
        return f'sftp://{userinfo}@127.0.0.1:{self.port}/file.txt{query}'

    def stop(self):
        self.stopping.set()
        self.thread.join(2)
        self.listener.close()
        for transport in self.transports:
            transport.close()


@pytest.fixture
def server():
    instance = LoopbackServer()
    yield instance
    instance.stop()


@pytest.fixture
def key_file(tmp_path):
    return tmp_path / 'key'


def connect(url, **kwargs):
    with SFTPClient(url, **kwargs):
        pass


def assert_key_login(server, key, url=None, **kwargs):
    server.authorized = public_blob(key)
    connect(url or server.url(), **kwargs)
    assert 'publickey' in server.accepted


@pytest.mark.parametrize(
    'kind,fmt',
    [
        ('rsa', PEM),
        ('rsa', OPENSSH),
        ('p256', PEM),
        ('p256', OPENSSH),
        ('p384', PEM),
        ('p384', OPENSSH),
        ('p521', PEM),
        ('p521', OPENSSH),
        ('ed25519', OPENSSH),
    ],
)
def test_s1_unprotected_key(server, key_file, kind, fmt):
    key = make_key(kind)
    key_file.write_bytes(key_bytes(key, fmt))
    assert_key_login(server, key, private_key_path=str(key_file))


@pytest.mark.parametrize(
    'kind,fmt',
    [
        ('rsa', PEM),
        ('rsa', OPENSSH),
        ('p256', PEM),
        ('p256', OPENSSH),
        ('ed25519', OPENSSH),
    ],
)
def test_s2_protected_key(server, key_file, kind, fmt):
    key = make_key(kind)
    key_file.write_bytes(key_bytes(key, fmt, SECRET))
    assert_key_login(
        server, key, private_key_path=str(key_file), private_key_password=SECRET
    )


def test_s2_protected_key_from_url_query(server, key_file):
    key = make_key('ed25519')
    key_file.write_bytes(key_bytes(key, OPENSSH, SECRET))
    query = f'?private_key_path={key_file}&private_key_password={SECRET}'
    assert_key_login(server, key, url=server.url(query=query))


def test_s2_non_ascii_password(server, key_file):
    password = 'contrase\u00f1a-\u20ac'
    key = make_key('p256')
    key_file.write_bytes(key_bytes(key, OPENSSH, password))
    assert_key_login(
        server, key, private_key_path=str(key_file), private_key_password=password
    )


@pytest.mark.parametrize(
    'kind,fmt',
    [
        ('rsa', PEM),
        ('rsa', OPENSSH),
        ('p256', PEM),
        ('p256', OPENSSH),
        ('ed25519', OPENSSH),
    ],
)
def test_s3_password_for_unprotected_key(server, key_file, kind, fmt):
    key = make_key(kind)
    key_file.write_bytes(key_bytes(key, fmt))
    assert_key_login(
        server, key, private_key_path=str(key_file), private_key_password=SECRET
    )


@pytest.mark.parametrize(
    'contents',
    [
        b'',
        b'this is not a key\n',
        b'-----BEGIN BOGUS PRIVATE KEY-----\nabc\n',
        bytes(range(256)) * 4,
    ],
    ids=['empty', 'text', 'bogus-header', 'binary'],
)
def test_s4_not_a_key(server, key_file, contents):
    key_file.write_bytes(contents)
    with pytest.raises(exceptions.FTPError):
        connect(server.url(), private_key_path=str(key_file))


@pytest.mark.parametrize('fmt', [PEM, OPENSSH])
def test_s4_truncated_key(server, key_file, fmt):
    lines = key_bytes(make_key('rsa'), fmt).splitlines(keepends=True)
    body = lines[1:-1]
    key_file.write_bytes(b''.join(lines[:1] + body[: len(body) // 3] + lines[-1:]))
    with pytest.raises(exceptions.FTPError):
        connect(server.url(), private_key_path=str(key_file))


def test_s4_unsupported_key_type(server, key_file):
    key_file.write_bytes(key_bytes(x25519.X25519PrivateKey.generate(), PKCS8))
    with pytest.raises(exceptions.FTPError):
        connect(server.url(), private_key_path=str(key_file))


@pytest.mark.parametrize(
    'kind,fmt',
    [
        ('rsa', PEM),
        ('rsa', OPENSSH),
        ('p256', PEM),
        ('p256', OPENSSH),
        ('ed25519', OPENSSH),
    ],
)
def test_s5_missing_password(server, key_file, kind, fmt):
    key_file.write_bytes(key_bytes(make_key(kind), fmt, SECRET))
    with pytest.raises(exceptions.FTPError):
        connect(server.url(), private_key_path=str(key_file))


@pytest.mark.parametrize(
    'kind,fmt', [('rsa', PEM), ('p256', OPENSSH), ('ed25519', OPENSSH)]
)
def test_s5_wrong_password(server, key_file, kind, fmt):
    key_file.write_bytes(key_bytes(make_key(kind), fmt, SECRET))
    with pytest.raises(exceptions.FTPError):
        connect(
            server.url(), private_key_path=str(key_file), private_key_password='wrong'
        )


def test_s6_missing_key_file(server, key_file):
    with pytest.raises(FileNotFoundError):
        connect(server.url(), private_key_path=str(key_file))


def test_s6_password_login(server):
    connect(server.url(userinfo=f'{USER}:{LOGIN_PASSWORD}'))
    assert server.accepted == ['password']


def test_s6_no_credentials(server):
    with pytest.raises(exceptions.FTPError):
        connect(server.url())
