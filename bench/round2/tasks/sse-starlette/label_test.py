import asyncio

import pytest

from sse_starlette import EventSourceResponse
from sse_starlette.event import JSONServerSentEvent, ServerSentEvent, ensure_bytes


def encode_event(retry):
    return ServerSentEvent("foo", retry=retry).encode()


def encode_json_event(retry):
    return JSONServerSentEvent("foo", retry=retry).encode()


def encode_dict(retry):
    return ensure_bytes({"data": "foo", "retry": retry}, "\r\n")


def assign_then_encode(retry):
    event = ServerSentEvent("foo", retry=5)
    event.retry = retry
    return event.encode()


ROUTES = [encode_event, encode_json_event, encode_dict, assign_then_encode]


# --- s1: booleans ---------------------------------------------------------


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("retry", [True, False])
def test_s1_bool_retry_raises_type_error(route, retry):
    with pytest.raises(TypeError):
        route(retry)


# --- s2: negative integers ------------------------------------------------


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("retry", [-1, -3000])
def test_s2_negative_retry_raises_value_error(route, retry):
    with pytest.raises(ValueError):
        route(retry)


# --- s3: valid values -----------------------------------------------------


@pytest.mark.parametrize("retry", [0, 1, 3000])
def test_s3_valid_retry_on_event(retry):
    expected = b"data: foo\r\nretry: " + str(retry).encode() + b"\r\n\r\n"
    assert encode_event(retry) == expected


def test_s3_zero_retry_on_json_event():
    assert encode_json_event(0) == b'data: "foo"\r\nretry: 0\r\n\r\n'


def test_s3_zero_retry_in_dict_uses_separator():
    chunk = ensure_bytes({"data": "foo", "retry": 0}, "\n")
    assert chunk == b"data: foo\nretry: 0\n\n"


def test_s3_none_retry_writes_no_field():
    assert encode_event(None) == b"data: foo\r\n\r\n"
    assert encode_dict(None) == b"data: foo\r\n\r\n"


# --- s4: other non-integer types ------------------------------------------


@pytest.mark.parametrize("retry", ["10", "", 1.5, 0.0])
def test_s4_non_integer_retry_raises_type_error(retry):
    with pytest.raises(TypeError):
        encode_event(retry)


# --- s5: bytearray chunks -------------------------------------------------


@pytest.mark.parametrize(
    "content",
    [
        b"event: delta\ndata: token\n\n",
        b"data: no terminator",
        b"",
        b"data: \xff\x00\xfe\r\n\r\n",
    ],
)
@pytest.mark.parametrize("sep", ["\r\n", "\n"])
def test_s5_bytearray_is_passed_through_as_bytes(content, sep):
    result = ensure_bytes(bytearray(content), sep)
    assert isinstance(result, bytes)
    assert result == content


def test_s5_result_is_independent_of_the_buffer():
    frame = bytearray(b"data: token\n\n")
    result = ensure_bytes(frame, "\r\n")
    frame.clear()
    assert result == b"data: token\n\n"


def test_s5_bytearray_yielded_from_response_with_reused_buffer():
    bodies = []

    async def content():
        buffer = bytearray(b"data: one\n\n")
        yield buffer
        buffer[:] = b"data: two\n\n"
        yield buffer
        buffer.clear()

    async def receive():
        await asyncio.Event().wait()

    async def send(message):
        if message["type"] == "http.response.body":
            bodies.append(message.get("body", b""))

    async def run():
        response = EventSourceResponse(content())
        scope = {"type": "http", "method": "GET", "headers": []}
        await asyncio.wait_for(response(scope, receive, send), timeout=10)

    asyncio.run(run())
    assert all(isinstance(body, bytes) for body in bodies)
    assert b"".join(bodies) == b"data: one\n\ndata: two\n\n"


# --- s6: other chunks are unchanged ---------------------------------------


@pytest.mark.parametrize("wrap", [bytes, memoryview])
def test_s6_bytes_and_memoryview_pass_through(wrap):
    result = ensure_bytes(wrap(b"data: raw\n\n"), "\r\n")
    assert isinstance(result, bytes)
    assert result == b"data: raw\n\n"


def test_s6_string_and_other_values_become_data_events():
    assert ensure_bytes("a\nb", "\n") == b"data: a\ndata: b\n\n"
    assert ensure_bytes(42, "\r\n") == b"data: 42\r\n\r\n"
    assert ensure_bytes([1, 2], "\r\n") == b"data: [1, 2]\r\n\r\n"


def test_s6_dict_and_event_objects_are_encoded():
    chunk = {"data": "foo", "event": "e", "id": "7", "retry": 10}
    expected = b"id: 7\nevent: e\ndata: foo\nretry: 10\n\n"
    assert ensure_bytes(chunk, "\n") == expected
    event = ServerSentEvent("foo", event="e", id="7", retry=10, sep="\n")
    assert ensure_bytes(event, "\r\n") == expected
