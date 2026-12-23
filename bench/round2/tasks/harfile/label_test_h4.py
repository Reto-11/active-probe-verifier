import io

import pytest

import harfile


def test_s3_unserializable_server_ip_on_first_call_ending_block_leaves_output_empty():
    buffer = io.StringIO()
    with pytest.raises(Exception):
        with harfile.open(buffer) as har:
            har.add_entry(
                startedDateTime="2024-01-01T00:00:00+00:00",
                time=1,
                request=harfile.Request(method="GET", url="http://127.0.0.1/", httpVersion="HTTP/1.1"),
                response=harfile.Response(status=200, statusText="OK", httpVersion="HTTP/1.1"),
                timings=harfile.Timings(send=0, wait=0, receive=0),
                serverIPAddress=b"127.0.0.1",
            )
    assert har.closed
    assert buffer.getvalue() == ""
