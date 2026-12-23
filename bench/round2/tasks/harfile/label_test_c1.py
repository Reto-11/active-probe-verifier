import io
import json

import pytest

import harfile


def _add_entry(har, request=None):
    har.add_entry(
        startedDateTime="2024-01-01T00:00:00+00:00",
        time=1,
        request=request
        or harfile.Request(method="GET", url="http://127.0.0.1/", httpVersion="HTTP/1.1"),
        response=harfile.Response(status=200, statusText="OK", httpVersion="HTTP/1.1"),
        timings=harfile.Timings(send=0, wait=0, receive=0),
    )


def test_s3_nested_unserializable_first_entry_leaves_no_trace():
    bad_request = harfile.Request(
        method="GET",
        url="http://127.0.0.1/",
        httpVersion="HTTP/1.1",
        headers=[harfile.Record(name="X", value=b"x")],
    )

    buffer = io.StringIO()
    har = harfile.open(buffer)
    with pytest.raises(TypeError):
        _add_entry(har, request=bad_request)
    _add_entry(har)
    har.close()

    expected_buffer = io.StringIO()
    expected_har = harfile.open(expected_buffer)
    _add_entry(expected_har)
    expected_har.close()

    data = json.loads(buffer.getvalue())
    assert len(data["log"]["entries"]) == 1
    assert buffer.getvalue() == expected_buffer.getvalue()
