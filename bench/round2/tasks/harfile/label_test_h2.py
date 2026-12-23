import io

import pytest

import harfile


def _kwargs(**extra):
    kwargs = dict(
        startedDateTime="2024-01-01T00:00:00+00:00",
        time=1,
        request=harfile.Request(method="GET", url="http://127.0.0.1/", httpVersion="HTTP/1.1"),
        response=harfile.Response(status=200, statusText="OK", httpVersion="HTTP/1.1"),
        timings=harfile.Timings(send=0, wait=0, receive=0),
    )
    kwargs.update(extra)
    return kwargs


def test_s3_caught_unserializable_cache_on_first_call_has_no_effect():
    expected = io.StringIO()
    with harfile.open(expected) as har:
        har.add_entry(**_kwargs())

    buffer = io.StringIO()
    with harfile.open(buffer) as har:
        with pytest.raises(Exception):
            har.add_entry(**_kwargs(cache=harfile.Cache(comment=b"note")))
        har.add_entry(**_kwargs())
    assert buffer.getvalue() == expected.getvalue()
