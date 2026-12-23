import io
import json

import pytest

import appier


class FakeResponse(object):
    def __init__(self, data=b"", exc=None):
        self.data = data
        self.exc = exc
        self.calls = 0

    def read(self, *args, **kwargs):
        self.calls += 1
        if self.exc is not None:
            raise self.exc
        return self.data


class FlakyResponse(object):
    def __init__(self, data, failures=1, exc=None):
        self.data = data
        self.failures = failures
        self.exc = exc or IOError("broken")
        self.calls = 0

    def read(self, *args, **kwargs):
        self.calls += 1
        if self.calls <= self.failures:
            raise self.exc
        return self.data


def make(data, extended=False, code=500):
    return appier.HTTPError(FakeResponse(data), code=code, extended=extended)


# ---------- reported case ----------


@pytest.mark.parametrize("extended", [False, True])
def test_reported_latin1_html(extended):
    error = appier.HTTPError(
        io.BytesIO(b"<html><body>caf\xe9</body></html>"),
        code=404,
        extended=extended,
    )
    assert error.read_json() is None


def test_valid_object():
    error = appier.HTTPError(io.BytesIO(b'{"code": 404}'), code=404, extended=False)
    assert error.read_json() == {"code": 404}


@pytest.mark.parametrize("extended", [False, True])
def test_invalid_utf8_variants(extended):
    for body in (
        b"\xff",
        b"\xff\xfe",
        b"\x80",
        b"\xc3",
        b"\xc0\xaf",
        b"\xed\xa0\x80",
        b'{"a": "caf\xe9"}',
        b'{"a": 1}\xff',
        b'\xff{"a": 1}',
        b"\xf4\x90\x80\x80",
    ):
        assert make(body, extended=extended).read_json() is None, body


def test_utf16_not_guessed():
    body = '{"a": 1}'.encode("utf-16")
    assert make(body).read_json() is None
    body = '{"a": 1}'.encode("utf-16-le")
    assert make(body).read_json() is None
    body = '{"a": 1}'.encode("utf-16-be")
    assert make(body).read_json() is None


def test_latin1_json_not_guessed():
    body = '{"name": "café"}'.encode("latin-1")
    assert make(body).read_json() is None


def test_no_replacement_or_dropping():
    # would parse if bad bytes were replaced or dropped
    assert make(b'{"a": "x\xffy"}').read_json() is None
    assert make(b'{"a": 1,\xff "b": 2}').read_json() is None
    assert make(b'[1,2,3]\xff').read_json() is None


# ---------- fetch failures ----------


@pytest.mark.parametrize("extended", [False, True])
@pytest.mark.parametrize(
    "exc",
    [
        IOError("broken"),
        OSError("reset"),
        ConnectionResetError("reset"),
        RuntimeError("x"),
        ValueError("x"),
        UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad"),
        KeyError("k"),
        Exception("generic"),
        TypeError("t"),
        AttributeError("a"),
    ],
)
def test_fetch_exception_returns_none(exc, extended):
    response = FakeResponse(exc=exc)
    error = appier.HTTPError(response, code=500, extended=extended)
    assert error.read_json() is None


def test_read_raises_original_after_read_json():
    exc = IOError("broken")
    response = FakeResponse(exc=exc)
    error = appier.HTTPError(response, code=500, extended=False)
    assert error.read_json() is None
    with pytest.raises(IOError) as info:
        error.read()
    assert info.value is exc


def test_read_raises_original_directly():
    exc = ConnectionResetError("reset")
    error = appier.HTTPError(FakeResponse(exc=exc), code=500, extended=False)
    with pytest.raises(ConnectionResetError) as info:
        error.read()
    assert info.value is exc


def test_failed_fetch_not_remembered():
    response = FlakyResponse(b'{"ok": true}', failures=1)
    error = appier.HTTPError(response, code=500, extended=False)
    assert error.read_json() is None
    assert error.read_json() == {"ok": True}
    assert response.calls == 2


def test_failed_fetch_then_read_succeeds():
    response = FlakyResponse(b"body", failures=1)
    error = appier.HTTPError(response, code=500, extended=False)
    assert error.read_json() is None
    assert error.read() == b"body"
    assert response.calls == 2


def test_multiple_failures_then_success():
    response = FlakyResponse(b"[1]", failures=3)
    error = appier.HTTPError(response, code=500, extended=False)
    for _ in range(3):
        assert error.read_json() is None
    assert error.read_json() == [1]
    assert response.calls == 4


@pytest.mark.parametrize("exc", [KeyboardInterrupt(), SystemExit(1)])
def test_base_exceptions_propagate(exc):
    error = appier.HTTPError(FakeResponse(exc=exc), code=500, extended=False)
    with pytest.raises(type(exc)):
        error.read_json()


# ---------- no response ----------


@pytest.mark.parametrize("extended", [False, True])
def test_no_response(extended):
    error = appier.HTTPError(None, code=500, extended=extended)
    assert error.read_json() is None


def test_no_response_with_error_argument():
    error = appier.HTTPError(None, code=500, extended=False)
    assert error.read_json(error=io.BytesIO(b'{"a": 1}')) == {"a": 1}


def test_no_response_repeated():
    error = appier.HTTPError(None, code=500, extended=False)
    assert error.read_json() is None
    assert error.read_json() is None


# ---------- error argument ----------


def test_error_argument_valid():
    error = appier.HTTPError(None, code=500, extended=False)
    assert error.read_json(error=FakeResponse(b"[1, 2]")) == [1, 2]


def test_error_argument_bad_encoding():
    error = appier.HTTPError(None, code=500, extended=False)
    assert error.read_json(error=FakeResponse(b"caf\xe9")) is None


def test_error_argument_failing():
    error = appier.HTTPError(None, code=500, extended=False)
    assert error.read_json(error=FakeResponse(exc=IOError("x"))) is None


def test_error_argument_failing_with_own_response():
    error = appier.HTTPError(FakeResponse(b"{}"), code=500, extended=False)
    assert error.read_json(error=FakeResponse(exc=OSError("x"))) is None


# ---------- valid JSON of any type ----------


@pytest.mark.parametrize(
    "body,expected",
    [
        (b'{"a": 1}', {"a": 1}),
        (b"[1, 2, 3]", [1, 2, 3]),
        (b'"hello"', "hello"),
        (b"42", 42),
        (b"-1.5", -1.5),
        (b"0", 0),
        (b"false", False),
        (b"true", True),
        (b"{}", {}),
        (b"[]", []),
        (b'""', ""),
        (b'  {"a": [1, {"b": null}]}  \n', {"a": [1, {"b": None}]}),
        ('{"name": "café"}'.encode("utf-8"), {"name": "café"}),
        ('{"emoji": "\U0001f600"}'.encode("utf-8"), {"emoji": "\U0001f600"}),
        (b'{"a": "\\u00e9"}', {"a": "\u00e9"}),
    ],
)
@pytest.mark.parametrize("extended", [False, True])
def test_valid_json_bytes(body, expected, extended):
    result = make(body, extended=extended).read_json()
    assert result == expected
    assert type(result) is type(expected)


def test_json_null_is_none():
    assert make(b"null").read_json() is None


@pytest.mark.parametrize(
    "body,expected",
    [
        ('{"a": 1}', {"a": 1}),
        ("[1]", [1]),
        ('"x"', "x"),
        ("false", False),
        ("0", 0),
        ("{}", {}),
        ("[]", []),
        ('{"n": "café"}', {"n": "café"}),
    ],
)
def test_valid_json_text_body(body, expected):
    result = make(body).read_json()
    assert result == expected
    assert type(result) is type(expected)


def test_text_body_invalid_json():
    assert make("<html>").read_json() is None
    assert make("").read_json() is None


def test_bytearray_or_other_not_raising():
    # whatever the type, must not raise an ordinary exception
    for data in (bytearray(b'{"a": 1}'), 123, object(), [1, 2], {"a": 1}):
        try:
            make(data).read_json()
        except Exception as exc:  # pragma: no cover
            pytest.fail("raised %r for %r" % (exc, data))


# ---------- non-JSON ----------


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"   ",
        b"<html></html>",
        b"{",
        b'{"a": }',
        b"[1, 2",
        b"undefined",
        b"NaN garbage",
        b"{'a': 1}",
        b"\xef\xbb\xbf{\"a\": 1} trailing",
        b"\x00\x01",
        b"{" * 100000,
    ],
)
@pytest.mark.parametrize("extended", [False, True])
def test_non_json_returns_none(body, extended):
    assert make(body, extended=extended).read_json() is None


def test_deeply_nested_does_not_raise():
    body = b"[" * 200000 + b"]" * 200000
    try:
        make(body).read_json()
    except Exception as exc:  # pragma: no cover
        pytest.fail("raised %r" % (exc,))


# ---------- larger input ----------


def test_large_valid_json():
    payload = {"items": [{"id": i, "name": "n%d" % i} for i in range(20000)]}
    body = json.dumps(payload).encode("utf-8")
    assert make(body).read_json() == payload


def test_large_invalid_utf8_at_end():
    body = b'{"a": "' + b"x" * 1000000 + b'\xff"}'
    assert make(body).read_json() is None


def test_large_multibyte_valid():
    payload = {"t": "é€\U0001f600" * 50000}
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    assert make(body).read_json() == payload


# ---------- caching / read behaviour ----------


def test_read_returns_body_as_received():
    body = b"<html>caf\xe9</html>"
    error = make(body)
    assert error.read() == body
    assert error.read_json() is None
    assert error.read() == body


def test_read_returns_text_as_received():
    error = make("plain")
    assert error.read() == "plain"


def test_fetched_once_with_unusable_body():
    response = FakeResponse(b"caf\xe9")
    error = appier.HTTPError(response, code=500, extended=False)
    for _ in range(3):
        assert error.read_json() is None
        assert error.read() == b"caf\xe9"
    assert response.calls == 1


def test_fetched_once_with_non_json_body():
    response = FakeResponse(b"<html>")
    error = appier.HTTPError(response, code=500, extended=False)
    error.read_json()
    error.read_json()
    error.read()
    assert response.calls == 1


def test_fetched_once_valid_body():
    response = FakeResponse(b'{"a": 1}')
    error = appier.HTTPError(response, code=500, extended=False)
    assert error.read() == b'{"a": 1}'
    assert error.read_json() == {"a": 1}
    assert error.read_json() == {"a": 1}
    assert response.calls == 1


def test_fetched_once_falsy_valid_body_json():
    response = FakeResponse(b"false")
    error = appier.HTTPError(response, code=500, extended=False)
    assert error.read_json() is False
    assert error.read_json() is False
    assert response.calls == 1


def test_empty_body_fetched_once():
    response = FakeResponse(b"")
    error = appier.HTTPError(response, code=500, extended=False)
    assert error.read_json() is None
    assert error.read_json() is None
    assert response.calls == 1


def test_attributes_unchanged():
    response = FakeResponse(b"{}")
    error = appier.HTTPError(response, code=418, extended=False)
    assert error.code == 418
    assert error.error is response
    assert isinstance(error, Exception)
