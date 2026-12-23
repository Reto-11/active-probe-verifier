import io
import socket

import pytest

import appier


class Response(object):
    """Response whose successive reads give the provided results, the
    last one being repeated, exceptions are raised."""

    def __init__(self, *results):
        self.results = results
        self.calls = 0

    def read(self):
        index = min(self.calls, len(self.results) - 1)
        self.calls += 1
        result = self.results[index]
        if isinstance(result, BaseException):
            raise result
        return result


class CustomError(Exception):
    pass


def build(response, extended=False):
    return appier.HTTPError(response, code=502, extended=extended)


@pytest.mark.parametrize(
    "body",
    [
        b"<html><body>caf\xe9</body></html>",
        b'{"name": "caf\xe9"}',
        b'\xff{"code": 1}',
        b'{"code": 1}\xc3',
        b'"\xed\xa0\x80"',
        u'{"code": 1}'.encode("utf-16"),
        u'{"code": 1}'.encode("utf-16-le"),
        b'{"text": "' + b"a" * 200000 + b'\xe9"}',
    ],
    ids=[
        "latin1-html",
        "latin1-json",
        "bad-first-byte",
        "truncated-last-byte",
        "encoded-surrogate",
        "utf16-bom",
        "utf16-no-bom",
        "large",
    ],
)
def test_s1_undecodable_body(body):
    assert build(Response(body)).read_json() is None


def test_s1_undecodable_body_extended():
    error = build(Response(b'{"name": "caf\xe9"}'), extended=True)
    assert error.read_json() is None


def test_s1_undecodable_body_explicit_response():
    error = build(None)
    assert error.read_json(error=Response(b'{"name": "caf\xe9"}')) is None


@pytest.mark.parametrize(
    "exception",
    [
        IOError("connection closed"),
        socket.timeout("timed out"),
        ValueError("bad chunk"),
        RuntimeError("broken"),
        AttributeError("missing"),
        CustomError("custom"),
    ],
    ids=["io", "timeout", "value", "runtime", "attribute", "custom"],
)
def test_s2_failed_fetch(exception):
    assert build(Response(exception)).read_json() is None


def test_s2_closed_stream():
    stream = io.BytesIO(b'{"code": 1}')
    stream.close()
    assert build(stream).read_json() is None


def test_s2_no_response():
    assert build(None).read_json() is None


def test_s2_failed_fetch_explicit_response():
    error = build(None)
    assert error.read_json(error=Response(IOError("closed"))) is None


@pytest.mark.parametrize(
    "body, expected",
    [
        (b'{"name": "Ol\xc3\xa1", "code": 404}', {"name": u"Ol\xe1", "code": 404}),
        (b'["first", "second"]', ["first", "second"]),
        (b'"text"', u"text"),
        (b"0", 0),
        (b"false", False),
        (b"{}", {}),
    ],
    ids=["object", "list", "string", "zero", "false", "empty-object"],
)
def test_s3_valid_json(body, expected):
    result = build(Response(body)).read_json()
    assert result == expected
    assert type(result) is type(expected)


def test_s3_valid_json_text_body():
    error = build(Response(u'{"name": "Ol\xe1"}'))
    assert error.read_json() == {"name": u"Ol\xe1"}


@pytest.mark.parametrize(
    "body",
    [b"", u"", b"<html>not found</html>", b'{"code": '],
    ids=["empty-bytes", "empty-text", "html", "truncated-json"],
)
def test_s3_not_json(body):
    assert build(Response(body)).read_json() is None


def test_s4_read_raises_original_exception():
    exception = IOError("connection closed")
    error = build(Response(exception))
    with pytest.raises(IOError) as before:
        error.read()
    assert before.value is exception
    assert error.read_json() is None
    with pytest.raises(IOError) as after:
        error.read()
    assert after.value is exception


@pytest.mark.parametrize(
    "body", [b'{"name": "caf\xe9"}', b'{"code": 1}'], ids=["undecodable", "valid"]
)
def test_s4_read_returns_raw_body(body):
    error = build(Response(body))
    error.read_json()
    result = error.read()
    assert isinstance(result, bytes)
    assert result == body


def test_s5_valid_body_fetched_once():
    response = Response(b'{"code": 1}', IOError("already consumed"))
    error = build(response)
    assert error.read_json() == {"code": 1}
    assert error.read_json() == {"code": 1}
    assert error.read() == b'{"code": 1}'
    assert response.calls == 1


def test_s5_undecodable_body_fetched_once():
    response = Response(b"caf\xe9", b'{"code": 1}')
    error = build(response)
    assert error.read_json() is None
    assert error.read_json() is None
    assert error.read() == b"caf\xe9"
    assert response.calls == 1


def test_s5_failed_fetch_is_retried():
    response = Response(IOError("temporary"), b'{"code": 1}')
    error = build(response)
    assert error.read_json() is None
    assert error.read_json() == {"code": 1}
    assert response.calls == 2


@pytest.mark.parametrize("kind", [KeyboardInterrupt, SystemExit])
def test_s6_exit_exceptions_propagate(kind):
    error = build(Response(kind()))
    with pytest.raises(kind):
        error.read_json()
