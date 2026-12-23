import http.client
import io
import socket

import pytest

import appier


class Body(object):
    """Fake underlying response whose read() follows a script of outcomes.

    Each call consumes the next outcome; the last outcome is repeated.
    Exception instances in the script are raised instead of returned.
    """

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    def read(self):
        self.calls += 1
        if len(self.outcomes) > 1:
            outcome = self.outcomes.pop(0)
        else:
            outcome = self.outcomes[0]
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


class CustomFailure(Exception):
    pass


def make(body, extended=False):
    return appier.HTTPError(body, code=404, extended=extended)


def bare():
    return appier.HTTPError(None, code=404, extended=False)


def same(result, expected):
    return result == expected and type(result) is type(expected)


NON_UTF8 = [
    b"<html><body>caf\xe9</body></html>",
    b'{"name": "caf\xe9"}',
    b'"\xe9"',
    b'{"a": 1}\xff',
    b'\xff{"a": 1}',
    b'{"a": 1, "b": "\xc3"}',
    b'["\xc0\xaf"]',
    b'["\xed\xa0\x80"]',
    b'{"a": "x\x80y"}',
    '{"a": "\u00e9"}'.encode("latin-1"),
    '{"a": "\u00e9"}'.encode("cp1252"),
    '{"a": 1}'.encode("utf-16"),
    '{"a": 1}'.encode("utf-32"),
]

OTHER_ENCODINGS_NO_BOM = [
    '{"a": 1}'.encode("utf-16-le"),
    '{"a": 1}'.encode("utf-16-be"),
    '{"a": 1}'.encode("utf-32-le"),
    '{"a": 1}'.encode("utf-32-be"),
]

FAILURES = [
    lambda: IOError("broken"),
    lambda: OSError("broken"),
    lambda: ConnectionResetError("reset"),
    lambda: socket.timeout("timed out"),
    lambda: http.client.IncompleteRead(b'{"a"'),
    lambda: ValueError("bad"),
    lambda: RuntimeError("bad"),
    lambda: AttributeError("bad"),
    lambda: KeyError("bad"),
    lambda: TypeError("bad"),
    lambda: UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte"),
    lambda: CustomFailure("bad"),
    lambda: appier.HTTPError(None, code=500, extended=False),
]

FAILURE_IDS = [
    "ioerror",
    "oserror",
    "connreset",
    "timeout",
    "incompleteread",
    "valueerror",
    "runtimeerror",
    "attributeerror",
    "keyerror",
    "typeerror",
    "unicodedecodeerror",
    "custom",
    "httperror",
]

VALID = [
    ('{"code": 404}', {"code": 404}),
    ("[1, 2, 3]", [1, 2, 3]),
    ('"text"', "text"),
    ("42", 42),
    ("-1.5", -1.5),
    ("false", False),
    ("true", True),
    ("0", 0),
    ("{}", {}),
    ("[]", []),
    ('""', ""),
    (' \n{"a": [1, {"b": null}]}\n ', {"a": [1, {"b": None}]}),
    ('{"msg": "caf\u00e9 \u65e5\u672c"}', {"msg": "caf\u00e9 \u65e5\u672c"}),
    ('"\\u00e9"', "\u00e9"),
]

NOT_JSON = [
    "",
    "<html><body>not found</body></html>",
    "not json",
    "{",
    "   ",
    '{"a": 1} trailing',
    "{'a': 1}",
]


# S1


@pytest.mark.parametrize("data", NON_UTF8)
def test_s1_non_utf8_held_extended_off(data):
    assert make(Body(data)).read_json() is None


@pytest.mark.parametrize("data", NON_UTF8)
def test_s1_non_utf8_held_extended_on(data):
    error = make(Body(data), extended=True)
    assert error.read_json() is None


@pytest.mark.parametrize("data", NON_UTF8)
def test_s1_non_utf8_passed_as_error(data):
    assert bare().read_json(error=Body(data)) is None


@pytest.mark.parametrize("data", NON_UTF8)
def test_s1_non_utf8_bytesio_repeated(data):
    error = make(io.BytesIO(data))
    assert error.read_json() is None
    assert error.read_json() is None


@pytest.mark.parametrize("data", OTHER_ENCODINGS_NO_BOM)
def test_s1_other_encoding_without_bom_not_guessed(data):
    assert make(Body(data)).read_json() is None
    assert make(Body(data), extended=True).read_json() is None
    assert bare().read_json(error=Body(data)) is None


# S2


@pytest.mark.parametrize("factory", FAILURES, ids=FAILURE_IDS)
def test_s2_fetch_failure_held(factory):
    error = make(Body(factory()))
    assert error.read_json() is None
    assert error.read_json() is None


@pytest.mark.parametrize("factory", FAILURES, ids=FAILURE_IDS)
def test_s2_fetch_failure_passed_as_error(factory):
    error = bare()
    body = Body(factory())
    assert error.read_json(error=body) is None
    assert error.read_json(error=body) is None


def test_s2_no_underlying_response():
    error = bare()
    assert error.read_json() is None
    assert error.read_json() is None
    assert error.read_json(error=None) is None


def test_s2_no_underlying_response_without_code():
    error = appier.HTTPError(None, extended=False)
    assert error.read_json() is None


# S3


@pytest.mark.parametrize("text,expected", VALID)
def test_s3_valid_json_bytes(text, expected):
    result = make(Body(text.encode("utf-8"))).read_json()
    assert same(result, expected)


@pytest.mark.parametrize("text,expected", VALID)
def test_s3_valid_json_text(text, expected):
    result = make(Body(text)).read_json()
    assert same(result, expected)


@pytest.mark.parametrize("text,expected", VALID)
def test_s3_valid_json_passed_as_error(text, expected):
    assert same(bare().read_json(error=Body(text.encode("utf-8"))), expected)
    assert same(bare().read_json(error=Body(text)), expected)


@pytest.mark.parametrize("text,expected", VALID)
def test_s3_valid_json_extended_on(text, expected):
    error = make(Body(text.encode("utf-8")), extended=True)
    assert same(error.read_json(), expected)


@pytest.mark.parametrize("text", NOT_JSON)
def test_s3_empty_or_non_json_gives_none(text):
    assert make(Body(text.encode("utf-8"))).read_json() is None
    assert make(Body(text)).read_json() is None
    assert bare().read_json(error=Body(text.encode("utf-8"))) is None
    assert make(io.BytesIO(text.encode("utf-8")), extended=True).read_json() is None


# S4

ALL_BODIES = NON_UTF8 + OTHER_ENCODINGS_NO_BOM + [b'{"code": 404}', b"", b"<html></html>"]


@pytest.mark.parametrize("data", ALL_BODIES)
def test_s4_read_returns_exact_bytes_after_read_json(data):
    error = make(Body(data))
    error.read_json()
    result = error.read()
    assert type(result) is bytes
    assert result == data


@pytest.mark.parametrize("data", ALL_BODIES)
def test_s4_read_returns_exact_bytes_extended_on(data):
    error = make(Body(data), extended=True)
    error.read_json()
    result = error.read()
    assert type(result) is bytes
    assert result == data


@pytest.mark.parametrize("text", ['{"a": 1}', "plain text", "", "caf\u00e9"])
def test_s4_read_returns_exact_text(text):
    error = make(Body(text))
    error.read_json()
    result = error.read()
    assert type(result) is str
    assert result == text


@pytest.mark.parametrize("factory", FAILURES, ids=FAILURE_IDS)
def test_s4_read_raises_original_after_read_json(factory):
    exc = factory()
    body = Body(exc)
    error = make(body)
    assert error.read_json() is None
    with pytest.raises(type(exc)) as info:
        error.read()
    assert info.value is exc
    with pytest.raises(type(exc)) as info:
        error.read(error=body)
    assert info.value is exc


def test_s4_read_raises_before_and_after_read_json():
    exc = ConnectionResetError("reset")
    error = make(Body(exc))
    with pytest.raises(ConnectionResetError) as info:
        error.read()
    assert info.value is exc
    assert error.read_json() is None
    with pytest.raises(ConnectionResetError) as info:
        error.read()
    assert info.value is exc


# S5

ONCE_BODIES = [
    b'{"code": 404}',
    b"<html>caf\xe9</html>",
    b"not json",
    b"",
    b"\xff\xfe",
    "",
    '{"a": 1}',
    "text",
]


@pytest.mark.parametrize("data", ONCE_BODIES)
def test_s5_successful_fetch_only_once(data):
    body = Body(data, b'{"second": true}')
    error = make(body)
    first = error.read_json()
    assert error.read_json() == first
    assert error.read() == data
    assert error.read_json(error=body) == first
    assert error.read(error=body) == data
    assert error.read() == data
    assert body.calls == 1


@pytest.mark.parametrize("data", ONCE_BODIES)
def test_s5_read_first_then_read_json_once(data):
    body = Body(data, b'{"second": true}')
    error = make(body)
    assert error.read() == data
    first = error.read_json()
    assert error.read_json() == first
    assert error.read() == data
    assert body.calls == 1


@pytest.mark.parametrize("data", [b'{"code": 404}', b"caf\xe9", b""])
def test_s5_extended_on_fetches_once(data):
    body = Body(data, b'{"second": true}')
    error = make(body, extended=True)
    error.read_json()
    error.read_json()
    assert error.read() == data
    assert body.calls == 1


def test_s5_failed_fetch_retried_by_read_json():
    body = Body(ConnectionResetError("reset"), b'{"a": 1}')
    error = make(body)
    assert error.read_json() is None
    assert error.read_json() == {"a": 1}
    assert error.read_json() == {"a": 1}
    assert error.read() == b'{"a": 1}'
    assert body.calls == 2


def test_s5_failed_fetch_retried_by_read():
    body = Body(IOError("broken"), b"[1]")
    error = make(body)
    assert error.read_json() is None
    assert error.read() == b"[1]"
    assert error.read_json() == [1]
    assert body.calls == 2


def test_s5_read_failure_then_read_json_success():
    body = Body(socket.timeout("t"), b'"ok"')
    error = make(body)
    with pytest.raises(socket.timeout):
        error.read()
    assert error.read_json() == "ok"
    assert error.read() == b'"ok"'
    assert body.calls == 2


def test_s5_several_failures_then_success():
    body = Body(IOError("a"), ValueError("b"), CustomFailure("c"), b'{"b": false}')
    error = make(body)
    assert error.read_json() is None
    assert error.read_json() is None
    assert error.read_json() is None
    assert error.read_json() == {"b": False}
    assert body.calls == 4
    assert error.read() == b'{"b": false}'
    assert body.calls == 4


def test_s5_failed_fetch_retried_via_error_argument():
    body = Body(RuntimeError("x"), b'{"c": 3}')
    error = bare()
    assert error.read_json(error=body) is None
    assert error.read_json(error=body) == {"c": 3}
    assert error.read_json(error=body) == {"c": 3}
    assert body.calls == 2


def test_s5_failure_then_unusable_body_is_cached():
    body = Body(IOError("x"), b"caf\xe9", b'{"late": 1}')
    error = make(body)
    assert error.read_json() is None
    assert error.read_json() is None
    assert error.read_json() is None
    assert error.read() == b"caf\xe9"
    assert body.calls == 2


def test_s5_interrupt_not_remembered():
    body = Body(KeyboardInterrupt(), b"[2]")
    error = make(body)
    with pytest.raises(KeyboardInterrupt):
        error.read_json()
    assert error.read_json() == [2]
    assert body.calls == 2


# S6


@pytest.mark.parametrize("exc_type", [KeyboardInterrupt, SystemExit])
def test_s6_interrupt_propagates_held(exc_type):
    error = make(Body(exc_type()))
    with pytest.raises(exc_type):
        error.read_json()
    with pytest.raises(exc_type):
        error.read_json()


@pytest.mark.parametrize("exc_type", [KeyboardInterrupt, SystemExit])
def test_s6_interrupt_propagates_passed_as_error(exc_type):
    error = bare()
    with pytest.raises(exc_type):
        error.read_json(error=Body(exc_type()))


def test_s6_system_exit_with_code_is_original():
    exc = SystemExit(3)
    error = make(Body(exc))
    with pytest.raises(SystemExit) as info:
        error.read_json()
    assert info.value is exc
