import base64
import urllib.parse
from unittest import mock

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa, x25519
from paramiko import ECDSAKey, Ed25519Key, RSAKey

from tentaclio.clients import exceptions, ftp_client

PASSWORD = "s3cret-pass"
UNICODE_PASSWORD = "pässwörd-日本語-🔑"

_KEY_CACHE = {}


def _make_key(kind):
    if kind not in _KEY_CACHE:
        if kind == "rsa2048":
            k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        elif kind == "rsa3072":
            k = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        elif kind == "ec256":
            k = ec.generate_private_key(ec.SECP256R1())
        elif kind == "ec384":
            k = ec.generate_private_key(ec.SECP384R1())
        elif kind == "ec521":
            k = ec.generate_private_key(ec.SECP521R1())
        elif kind == "ed25519":
            k = ed25519.Ed25519PrivateKey.generate()
        else:
            raise ValueError(kind)
        _KEY_CACHE[kind] = k
    return _KEY_CACHE[kind]


def _expected_class(kind):
    if kind.startswith("rsa"):
        return RSAKey
    if kind.startswith("ec"):
        return ECDSAKey
    return Ed25519Key


def _public_blob(key):
    line = key.public_key().public_bytes(
        serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH
    )
    return base64.b64decode(line.split()[1])


def _serialize(key, fmt, password=None):
    if fmt == "pem":
        pf = serialization.PrivateFormat.TraditionalOpenSSL
    elif fmt == "openssh":
        pf = serialization.PrivateFormat.OpenSSH
    else:
        pf = serialization.PrivateFormat.PKCS8
    if password is None:
        enc = serialization.NoEncryption()
    else:
        enc = serialization.BestAvailableEncryption(password.encode("utf-8"))
    return key.private_bytes(serialization.Encoding.PEM, pf, enc)


@pytest.fixture
def transport(monkeypatch):
    fake = mock.MagicMock()
    monkeypatch.setattr(ftp_client, "Transport", mock.MagicMock(return_value=fake))
    monkeypatch.setattr(ftp_client.sftp_client.SFTPClient, "from_transport", mock.MagicMock())
    return fake


def _write(tmp_path, data, name="key"):
    p = tmp_path / name
    if isinstance(data, str):
        data = data.encode("utf-8")
    p.write_bytes(data)
    return str(p)


def _connect(path, password=None, url="sftp://user@localhost/f.txt", **kw):
    if path is not None:
        kw["private_key_path"] = path
    if password is not None:
        kw["private_key_password"] = password
    client = ftp_client.SFTPClient(url, **kw)
    with client:
        pass


def _assert_used(transport, kind):
    assert transport.auth_publickey.call_count == 1
    username, used = transport.auth_publickey.call_args[0]
    assert username == "user"
    assert isinstance(used, _expected_class(kind))
    assert used.asbytes() == _public_blob(_make_key(kind))
    transport.auth_password.assert_not_called()


CASES = [
    ("rsa2048", "pem"),
    ("rsa2048", "openssh"),
    ("ec256", "pem"),
    ("ec256", "openssh"),
    ("ec384", "pem"),
    ("ec384", "openssh"),
    ("ec521", "pem"),
    ("ec521", "openssh"),
    ("ed25519", "openssh"),
]
IDS = [f"{k}-{f}" for k, f in CASES]


@pytest.mark.parametrize("kind,fmt", CASES, ids=IDS)
def test_unprotected_key(kind, fmt, tmp_path, transport):
    path = _write(tmp_path, _serialize(_make_key(kind), fmt))
    _connect(path)
    _assert_used(transport, kind)


@pytest.mark.parametrize("kind,fmt", CASES, ids=IDS)
def test_protected_key(kind, fmt, tmp_path, transport):
    path = _write(tmp_path, _serialize(_make_key(kind), fmt, PASSWORD))
    _connect(path, PASSWORD)
    _assert_used(transport, kind)


@pytest.mark.parametrize("kind,fmt", CASES, ids=IDS)
def test_unprotected_key_with_superfluous_password(kind, fmt, tmp_path, transport):
    path = _write(tmp_path, _serialize(_make_key(kind), fmt))
    _connect(path, PASSWORD)
    _assert_used(transport, kind)


@pytest.mark.parametrize("kind,fmt", CASES, ids=IDS)
def test_protected_key_unicode_password(kind, fmt, tmp_path, transport):
    path = _write(tmp_path, _serialize(_make_key(kind), fmt, UNICODE_PASSWORD))
    _connect(path, UNICODE_PASSWORD)
    _assert_used(transport, kind)


@pytest.mark.parametrize("kind,fmt", CASES, ids=IDS)
def test_protected_key_wrong_password(kind, fmt, tmp_path, transport):
    path = _write(tmp_path, _serialize(_make_key(kind), fmt, PASSWORD))
    with pytest.raises(exceptions.FTPError):
        _connect(path, "not-the-password")
    transport.auth_publickey.assert_not_called()


@pytest.mark.parametrize("kind,fmt", CASES, ids=IDS)
def test_protected_key_missing_password(kind, fmt, tmp_path, transport):
    path = _write(tmp_path, _serialize(_make_key(kind), fmt, PASSWORD))
    with pytest.raises(exceptions.FTPError):
        _connect(path)
    transport.auth_publickey.assert_not_called()


@pytest.mark.parametrize("kind,fmt", [("ed25519", "openssh"), ("rsa2048", "pem")])
def test_unicode_password_wrong_normalisation_or_ascii_fails(kind, fmt, tmp_path, transport):
    path = _write(tmp_path, _serialize(_make_key(kind), fmt, UNICODE_PASSWORD))
    with pytest.raises(exceptions.FTPError):
        _connect(path, "pasword-")


@pytest.mark.parametrize("kind,fmt", [("rsa2048", "pem"), ("ec256", "openssh"), ("ed25519", "openssh")])
def test_empty_string_password_on_protected_key_fails(kind, fmt, tmp_path, transport):
    path = _write(tmp_path, _serialize(_make_key(kind), fmt, PASSWORD))
    with pytest.raises(exceptions.FTPError):
        _connect(path, "")


def test_larger_rsa_key_pem(tmp_path, transport):
    path = _write(tmp_path, _serialize(_make_key("rsa3072"), "pem", PASSWORD))
    _connect(path, PASSWORD)
    _assert_used(transport, "rsa3072")


def test_larger_rsa_key_openssh(tmp_path, transport):
    path = _write(tmp_path, _serialize(_make_key("rsa3072"), "openssh"))
    _connect(path)
    _assert_used(transport, "rsa3072")


def test_long_password(tmp_path, transport):
    pw = "x" * 500 + "é"
    path = _write(tmp_path, _serialize(_make_key("ed25519"), "openssh", pw))
    _connect(path, pw)
    _assert_used(transport, "ed25519")


def test_password_with_spaces_and_symbols(tmp_path, transport):
    pw = "  a b\t!@#$%^&*()  "
    path = _write(tmp_path, _serialize(_make_key("rsa2048"), "pem", pw))
    _connect(path, pw)
    _assert_used(transport, "rsa2048")


# ---- query parameters ----


@pytest.mark.parametrize("kind,fmt", CASES, ids=IDS)
def test_query_params_protected(kind, fmt, tmp_path, transport):
    path = _write(tmp_path, _serialize(_make_key(kind), fmt, PASSWORD))
    q = urllib.parse.quote(path, safe="/")
    url = f"sftp://user@localhost/f.txt?private_key_path={q}&private_key_password={PASSWORD}"
    _connect(None, url=url)
    _assert_used(transport, kind)


@pytest.mark.parametrize("kind,fmt", [("rsa2048", "pem"), ("ec384", "openssh"), ("ed25519", "openssh")])
def test_query_params_unprotected(kind, fmt, tmp_path, transport):
    path = _write(tmp_path, _serialize(_make_key(kind), fmt))
    q = urllib.parse.quote(path, safe="/")
    _connect(None, url=f"sftp://user@localhost/f.txt?private_key_path={q}")
    _assert_used(transport, kind)


def test_query_path_with_argument_password(tmp_path, transport):
    path = _write(tmp_path, _serialize(_make_key("ec256"), "pem", PASSWORD))
    q = urllib.parse.quote(path, safe="/")
    _connect(None, PASSWORD, url=f"sftp://user@localhost/f.txt?private_key_path={q}")
    _assert_used(transport, "ec256")


def test_query_wrong_password(tmp_path, transport):
    path = _write(tmp_path, _serialize(_make_key("ed25519"), "openssh", PASSWORD))
    q = urllib.parse.quote(path, safe="/")
    url = f"sftp://user@localhost/f.txt?private_key_path={q}&private_key_password=nope"
    with pytest.raises(exceptions.FTPError):
        _connect(None, url=url)


# ---- invalid contents ----


def _valid_pem():
    return _serialize(_make_key("rsa2048"), "pem").decode()


def _valid_openssh():
    return _serialize(_make_key("ed25519"), "openssh").decode()


BAD_CONTENTS = {
    "empty": b"",
    "whitespace": b"  \n\n",
    "text": b"hello world, this is not a key\n",
    "bogus_header": b"-----BEGIN BOGUS PRIVATE KEY-----\nabc\n",
    "rsa_bad_body": b"-----BEGIN RSA PRIVATE KEY-----\nabc\n-----END RSA PRIVATE KEY-----\n",
    "ec_bad_body": b"-----BEGIN EC PRIVATE KEY-----\nabc\n-----END EC PRIVATE KEY-----\n",
    "openssh_bad_body": b"-----BEGIN OPENSSH PRIVATE KEY-----\nabc\n-----END OPENSSH PRIVATE KEY-----\n",
    "dsa_bad_body": b"-----BEGIN DSA PRIVATE KEY-----\nabc\n-----END DSA PRIVATE KEY-----\n",
    "header_only": b"-----BEGIN OPENSSH PRIVATE KEY-----\n",
    "binary": bytes(range(256)) * 4,
    "invalid_utf8": b"\xff\xfe\xfd\x80\n\x81\x82",
    "public_key": None,
    "truncated_pem": None,
    "truncated_openssh": None,
}


def _bad_bytes(name):
    if name == "public_key":
        return (
            _make_key("rsa2048")
            .public_key()
            .public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH)
        )
    if name == "truncated_pem":
        return _valid_pem()[: len(_valid_pem()) // 2].encode()
    if name == "truncated_openssh":
        return _valid_openssh()[: len(_valid_openssh()) // 2].encode()
    return BAD_CONTENTS[name]


@pytest.mark.parametrize("name", sorted(BAD_CONTENTS))
def test_invalid_contents_raise_ftp_error(name, tmp_path, transport):
    path = _write(tmp_path, _bad_bytes(name))
    with pytest.raises(exceptions.FTPError):
        _connect(path)
    transport.auth_publickey.assert_not_called()


@pytest.mark.parametrize("name", ["empty", "text", "rsa_bad_body", "openssh_bad_body", "binary"])
def test_invalid_contents_with_password_raise_ftp_error(name, tmp_path, transport):
    path = _write(tmp_path, _bad_bytes(name))
    with pytest.raises(exceptions.FTPError):
        _connect(path, PASSWORD)


def test_pem_header_with_openssh_body_garbage(tmp_path, transport):
    path = _write(tmp_path, "-----BEGIN EC PRIVATE KEY-----\n!!!!\n-----END EC PRIVATE KEY-----\n")
    with pytest.raises(exceptions.FTPError):
        _connect(path)


# ---- unsupported key types ----


def test_x25519_pkcs8_unprotected(tmp_path, transport):
    key = x25519.X25519PrivateKey.generate()
    path = _write(tmp_path, _serialize(key, "pkcs8"))
    with pytest.raises(exceptions.FTPError):
        _connect(path)
    transport.auth_publickey.assert_not_called()


def test_x25519_pkcs8_protected(tmp_path, transport):
    key = x25519.X25519PrivateKey.generate()
    path = _write(tmp_path, _serialize(key, "pkcs8", PASSWORD))
    with pytest.raises(exceptions.FTPError):
        _connect(path, PASSWORD)
    transport.auth_publickey.assert_not_called()


def test_x25519_protected_without_password(tmp_path, transport):
    key = x25519.X25519PrivateKey.generate()
    path = _write(tmp_path, _serialize(key, "pkcs8", PASSWORD))
    with pytest.raises(exceptions.FTPError):
        _connect(path)


def test_x25519_raw_private_bytes_in_pem_wrapper(tmp_path, transport):
    key = x25519.X25519PrivateKey.generate()
    path = _write(tmp_path, _serialize(key, "pkcs8"))
    with pytest.raises(exceptions.FTPError):
        _connect(path, "whatever")


# ---- unchanged behaviour ----


def test_missing_key_file_raises_file_not_found(tmp_path, transport):
    with pytest.raises(FileNotFoundError):
        _connect(str(tmp_path / "does-not-exist"))


def test_missing_key_file_with_password_raises_file_not_found(tmp_path, transport):
    with pytest.raises(FileNotFoundError):
        _connect(str(tmp_path / "does-not-exist"), PASSWORD)


def test_missing_key_file_via_query(tmp_path, transport):
    q = urllib.parse.quote(str(tmp_path / "nope"), safe="/")
    with pytest.raises(FileNotFoundError):
        _connect(None, url=f"sftp://user@localhost/f.txt?private_key_path={q}")


def test_username_password_login(transport):
    _connect(None, url="sftp://user:pw@localhost/f.txt")
    transport.auth_password.assert_called_once_with("user", "pw")
    transport.auth_publickey.assert_not_called()


def test_neither_key_nor_password_raises_ftp_error(transport):
    with pytest.raises(exceptions.FTPError):
        _connect(None, url="sftp://user@localhost/f.txt")
    transport.auth_password.assert_not_called()
    transport.auth_publickey.assert_not_called()


def test_key_takes_precedence_over_url_password(tmp_path, transport):
    path = _write(tmp_path, _serialize(_make_key("ec256"), "openssh"))
    _connect(path, url="sftp://user:pw@localhost/f.txt")
    _assert_used(transport, "ec256")


def test_authentication_failure_still_ftp_error(tmp_path, transport):
    transport.is_authenticated.return_value = False
    path = _write(tmp_path, _serialize(_make_key("rsa2048"), "pem"))
    with pytest.raises(exceptions.FTPError):
        _connect(path)


def test_password_login_authentication_failure(transport):
    transport.is_authenticated.return_value = False
    with pytest.raises(exceptions.FTPError):
        _connect(None, url="sftp://user:pw@localhost/f.txt")


def test_key_file_not_modified(tmp_path, transport):
    data = _serialize(_make_key("ed25519"), "openssh", PASSWORD)
    path = _write(tmp_path, data)
    _connect(path, PASSWORD)
    with open(path, "rb") as fh:
        assert fh.read() == data


def test_reusable_client_after_failure_then_success(tmp_path, transport):
    bad = _write(tmp_path, b"junk", "bad")
    good = _write(tmp_path, _serialize(_make_key("rsa2048"), "openssh"), "good")
    with pytest.raises(exceptions.FTPError):
        _connect(bad)
    _connect(good)
    _assert_used(transport, "rsa2048")
