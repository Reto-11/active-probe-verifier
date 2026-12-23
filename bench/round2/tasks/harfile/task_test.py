import io
import json

import pytest

import harfile


def _add_entry(har):
    har.add_entry(
        startedDateTime="2024-01-01T00:00:00+00:00",
        time=1,
        request=harfile.Request(method="GET", url="http://127.0.0.1/", httpVersion="HTTP/1.1"),
        response=harfile.Response(status=200, statusText="OK", httpVersion="HTTP/1.1"),
        timings=harfile.Timings(send=0, wait=0, receive=0),
    )


def test_exception_after_entry_leaves_valid_har():
    buffer = io.StringIO()
    with pytest.raises(RuntimeError):
        with harfile.open(buffer) as har:
            _add_entry(har)
            raise RuntimeError("boom")
    assert har.closed
    assert len(json.loads(buffer.getvalue())["log"]["entries"]) == 1


def test_add_entry_after_close_is_rejected():
    buffer = io.StringIO()
    har = harfile.open(buffer)
    _add_entry(har)
    har.close()
    expected = buffer.getvalue()
    with pytest.raises(ValueError):
        _add_entry(har)
    assert buffer.getvalue() == expected
