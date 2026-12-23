import pytest

from sse_starlette.event import ServerSentEvent, ensure_bytes


def test_retry_true_is_refused():
    with pytest.raises(TypeError):
        ServerSentEvent("foo", retry=True).encode()


def test_retry_minus_one_is_refused():
    with pytest.raises(ValueError):
        ServerSentEvent("foo", retry=-1).encode()


def test_bytearray_frame_passes_through():
    frame = bytearray(b"data: token\n\n")
    assert ensure_bytes(frame, "\r\n") == b"data: token\n\n"
