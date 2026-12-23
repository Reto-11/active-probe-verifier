from sse_starlette.event import ensure_bytes


def test_s5_large_bytearray_passes_through_byte_for_byte():
    payload = b"data: x\n\n" * 10000
    buf = bytearray(payload)
    result = ensure_bytes(buf, "\r\n")
    assert type(result) is bytes
    assert result == payload
    buf.clear()
    assert result == payload
