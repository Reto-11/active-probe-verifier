import io

import pytest

import harfile


class Sink(io.TextIOBase):
    def __init__(self):
        super().__init__()
        self.parts = []

    def writable(self):
        return True

    def write(self, s):
        self.parts.append(s)
        return len(s)


def test_s3_failed_first_entry_on_unseekable_stream_leaves_output_empty():
    sink = Sink()
    with pytest.raises(Exception):
        with harfile.open(sink) as har:
            har.add_entry(
                startedDateTime="2024-01-01T00:00:00+00:00",
                time=1,
                request=harfile.Request(method="GET", url="http://127.0.0.1/", httpVersion="HTTP/1.1"),
                response=harfile.Response(status=200, statusText="OK", httpVersion="HTTP/1.1"),
                timings=harfile.Timings(send=0, wait=0, receive=0),
                comment=b"note",
            )
    assert har.closed
    assert "".join(sink.parts) == ""
