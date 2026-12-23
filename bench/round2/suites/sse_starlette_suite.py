import asyncio

import pytest

from sse_starlette.event import JSONServerSentEvent, ServerSentEvent, ensure_bytes

SEPS = ["\r\n", "\n", "\r"]

BAD_TYPES = [True, False, "100", "", 1.5, 1.0, 0.0, b"5", [1], (1,), {"a": 1}, object()]
NEGATIVES = [-1, -2, -1000, -(10**20)]
GOOD = [0, 1, 5, 3000, 2**31, 10**20]


# ---------------------------------------------------------------- retry: direct


@pytest.mark.parametrize("bad", BAD_TYPES)
def test_server_sent_event_retry_wrong_type_raises_type_error(bad):
    with pytest.raises(TypeError):
        ServerSentEvent("foo", retry=bad).encode()


@pytest.mark.parametrize("bad", NEGATIVES)
def test_server_sent_event_negative_retry_raises_value_error(bad):
    with pytest.raises(ValueError):
        ServerSentEvent("foo", retry=bad).encode()


@pytest.mark.parametrize("good", GOOD)
def test_server_sent_event_valid_retry_written(good):
    assert (
        ServerSentEvent("foo", retry=good).encode()
        == f"data: foo\r\nretry: {good}\r\n\r\n".encode()
    )


def test_retry_none_has_no_retry_field():
    out = ServerSentEvent("foo", retry=None).encode()
    assert out == b"data: foo\r\n\r\n"
    assert b"retry" not in out


def test_retry_zero_is_valid_and_written():
    assert ServerSentEvent(retry=0).encode() == b"retry: 0\r\n\r\n"


def test_retry_only_event_valid():
    assert ServerSentEvent(retry=1500).encode() == b"retry: 1500\r\n\r\n"


@pytest.mark.parametrize("sep", SEPS)
def test_valid_retry_with_custom_sep(sep):
    out = ServerSentEvent("a", retry=3, sep=sep).encode()
    assert out == f"data: a{sep}retry: 3{sep}{sep}".encode()


@pytest.mark.parametrize("sep", SEPS)
def test_invalid_retry_with_custom_sep(sep):
    with pytest.raises(TypeError):
        ServerSentEvent("a", retry=True, sep=sep).encode()
    with pytest.raises(ValueError):
        ServerSentEvent("a", retry=-1, sep=sep).encode()


def test_invalid_retry_without_data_still_refused():
    with pytest.raises(TypeError):
        ServerSentEvent(retry=True).encode()
    with pytest.raises(ValueError):
        ServerSentEvent(retry=-5).encode()


def test_invalid_retry_with_all_other_fields_still_refused():
    with pytest.raises(TypeError):
        ServerSentEvent(
            "d", event="e", id="1", comment="c", retry=True
        ).encode()
    with pytest.raises(ValueError):
        ServerSentEvent("d", event="e", id="1", comment="c", retry=-1).encode()


def test_all_fields_valid_output_unchanged():
    out = ServerSentEvent("d", event="e", id="1", comment="c", retry=7).encode()
    assert out == b": c\r\nid: 1\r\nevent: e\r\ndata: d\r\nretry: 7\r\n\r\n"


# ---------------------------------------------------------- retry: attribute


@pytest.mark.parametrize("bad", [True, False, "5", 2.5])
def test_assigned_retry_wrong_type_raises_type_error(bad):
    ev = ServerSentEvent("foo", retry=10)
    ev.retry = bad
    with pytest.raises(TypeError):
        ev.encode()


@pytest.mark.parametrize("bad", NEGATIVES)
def test_assigned_negative_retry_raises_value_error(bad):
    ev = ServerSentEvent("foo")
    ev.retry = bad
    with pytest.raises(ValueError):
        ev.encode()


def test_assigned_valid_retry_written():
    ev = ServerSentEvent("foo")
    ev.retry = 42
    assert ev.encode() == b"data: foo\r\nretry: 42\r\n\r\n"
    ev.retry = 0
    assert ev.encode() == b"data: foo\r\nretry: 0\r\n\r\n"
    ev.retry = None
    assert ev.encode() == b"data: foo\r\n\r\n"


def test_assigned_retry_through_ensure_bytes():
    ev = ServerSentEvent("foo")
    ev.retry = True
    with pytest.raises(TypeError):
        ensure_bytes(ev, "\r\n")
    ev.retry = -3
    with pytest.raises(ValueError):
        ensure_bytes(ev, "\r\n")


def test_event_recovers_after_fixing_retry():
    ev = ServerSentEvent("foo", retry=-1)
    with pytest.raises(ValueError):
        ev.encode()
    ev.retry = 9
    assert ev.encode() == b"data: foo\r\nretry: 9\r\n\r\n"


# ------------------------------------------------------------- retry: JSON


@pytest.mark.parametrize("bad", [True, False, "5", 1.5])
def test_json_event_wrong_type_retry(bad):
    with pytest.raises(TypeError):
        JSONServerSentEvent({"a": 1}, retry=bad).encode()


@pytest.mark.parametrize("bad", NEGATIVES)
def test_json_event_negative_retry(bad):
    with pytest.raises(ValueError):
        JSONServerSentEvent({"a": 1}, retry=bad).encode()


def test_json_event_valid_retry():
    assert (
        JSONServerSentEvent({"a": 1}, retry=250).encode()
        == b'data: {"a":1}\r\nretry: 250\r\n\r\n'
    )
    assert (
        JSONServerSentEvent({"a": 1}, retry=0).encode()
        == b'data: {"a":1}\r\nretry: 0\r\n\r\n'
    )


def test_json_event_assigned_retry():
    ev = JSONServerSentEvent([1, 2])
    ev.retry = True
    with pytest.raises(TypeError):
        ev.encode()
    ev.retry = -1
    with pytest.raises(ValueError):
        ev.encode()
    ev.retry = 4
    assert ev.encode() == b"data: [1,2]\r\nretry: 4\r\n\r\n"


def test_json_event_none_data_with_bad_retry():
    with pytest.raises(TypeError):
        JSONServerSentEvent(None, retry=True).encode()


# ------------------------------------------------------------ retry: dict


@pytest.mark.parametrize("bad", [True, False, "5", 2.5])
def test_dict_event_wrong_type_retry(bad):
    with pytest.raises(TypeError):
        ensure_bytes({"data": "foo", "retry": bad}, "\r\n")


@pytest.mark.parametrize("bad", NEGATIVES)
def test_dict_event_negative_retry(bad):
    with pytest.raises(ValueError):
        ensure_bytes({"data": "foo", "retry": bad}, "\r\n")


@pytest.mark.parametrize("sep", SEPS)
def test_dict_event_valid_retry(sep):
    assert (
        ensure_bytes({"data": "foo", "retry": 5}, sep)
        == f"data: foo{sep}retry: 5{sep}{sep}".encode()
    )


def test_dict_event_zero_and_none_retry():
    assert ensure_bytes({"data": "foo", "retry": 0}, "\r\n") == (
        b"data: foo\r\nretry: 0\r\n\r\n"
    )
    assert ensure_bytes({"data": "foo", "retry": None}, "\r\n") == (
        b"data: foo\r\n\r\n"
    )


def test_dict_event_does_not_mutate_input():
    d = {"data": "foo", "retry": 5}
    ensure_bytes(d, "\n")
    assert d == {"data": "foo", "retry": 5}


# --------------------------------------------------------------- bytearray


@pytest.mark.parametrize("sep", SEPS)
def test_bytearray_passes_through_any_sep(sep):
    assert ensure_bytes(bytearray(b"data: token\n\n"), sep) == b"data: token\n\n"


def test_bytearray_result_is_real_bytes():
    out = ensure_bytes(bytearray(b"data: x\n\n"), "\r\n")
    assert type(out) is bytes


def test_bytearray_result_independent_of_buffer_clear():
    buf = bytearray(b"data: x\n\n")
    out = ensure_bytes(buf, "\r\n")
    buf.clear()
    assert out == b"data: x\n\n"


def test_bytearray_result_independent_of_buffer_reuse():
    buf = bytearray(b"data: one\n\n")
    out = ensure_bytes(buf, "\r\n")
    buf[:] = b"data: two\n\n"
    buf.extend(b"more")
    assert out == b"data: one\n\n"


def test_empty_bytearray():
    out = ensure_bytes(bytearray(), "\r\n")
    assert out == b""
    assert type(out) is bytes


def test_bytearray_arbitrary_binary_content():
    raw = bytes(range(256)) * 4
    assert ensure_bytes(bytearray(raw), "\n") == raw


def test_bytearray_not_normalised_or_framed():
    raw = b"no terminator, \r bare cr, \n lf, \0 nul, \xff\xfe"
    assert ensure_bytes(bytearray(raw), "\r\n") == raw


def test_bytearray_looking_like_repr_not_stringified():
    out = ensure_bytes(bytearray(b"abc"), "\r\n")
    assert b"bytearray" not in out
    assert out == b"abc"


def test_large_bytearray():
    raw = b"data: " + b"x" * 2_000_000 + b"\n\n"
    out = ensure_bytes(bytearray(raw), "\r\n")
    assert out == raw
    assert type(out) is bytes


def test_bytearray_subclass():
    class MyBA(bytearray):
        pass

    out = ensure_bytes(MyBA(b"data: s\n\n"), "\r\n")
    assert out == b"data: s\n\n"
    assert type(out) is bytes


# ------------------------------------------------------- unchanged behaviour


def test_bytes_pass_through():
    assert ensure_bytes(b"data: a\n\n", "\r\n") == b"data: a\n\n"
    assert ensure_bytes(b"", "\r\n") == b""


def test_memoryview_pass_through():
    out = ensure_bytes(memoryview(b"data: a\n\n"), "\r\n")
    assert out == b"data: a\n\n"
    assert type(out) is bytes


def test_memoryview_of_bytearray_pass_through():
    buf = bytearray(b"data: m\n\n")
    out = ensure_bytes(memoryview(buf), "\r\n")
    assert out == b"data: m\n\n"
    assert type(out) is bytes
    buf.clear() if False else buf.__setitem__(0, 0x58)
    assert out == b"data: m\n\n"


@pytest.mark.parametrize("sep", SEPS)
def test_str_is_formatted_as_data(sep):
    assert ensure_bytes("hello", sep) == f"data: hello{sep}{sep}".encode()


def test_multiline_str():
    assert ensure_bytes("a\nb\r\nc", "\r\n") == (
        b"data: a\r\ndata: b\r\ndata: c\r\n\r\n"
    )


def test_unicode_str():
    assert ensure_bytes("héllo ✓", "\r\n") == "data: héllo ✓\r\n\r\n".encode()


@pytest.mark.parametrize("value", [123, 1.5, None, True, [1, 2], (1,)])
def test_other_values_are_stringified(value):
    assert ensure_bytes(value, "\r\n") == f"data: {value}\r\n\r\n".encode()


def test_dict_event_full():
    out = ensure_bytes(
        {"data": "d", "event": "e", "id": "1", "comment": "c", "retry": 3}, "\n"
    )
    assert out == b": c\nid: 1\nevent: e\ndata: d\nretry: 3\n\n"


def test_dict_sep_overridden_by_argument():
    assert ensure_bytes({"data": "x", "sep": "\r"}, "\n") == b"data: x\n\n"


def test_event_object_encoded_with_own_sep():
    ev = ServerSentEvent("x", sep="\n")
    assert ensure_bytes(ev, "\r\n") == b"data: x\n\n"


def test_json_event_through_ensure_bytes():
    assert ensure_bytes(JSONServerSentEvent({"k": "v"}), "\r\n") == (
        b'data: {"k":"v"}\r\n\r\n'
    )


def test_event_id_nul_still_refused():
    with pytest.raises(ValueError):
        ServerSentEvent("x", id="a\0b").encode()


def test_comment_and_multiline_unchanged():
    out = ServerSentEvent("a\nb", comment="c1\nc2", event="ev\n", id="i\r\nd").encode()
    assert out == b": c1\r\n: c2\r\nid: id\r\nevent: ev\r\ndata: a\r\ndata: b\r\n\r\n"


# ------------------------------------------------- EventSourceResponse


def _run_response(content, **kwargs):
    from sse_starlette.sse import EventSourceResponse

    async def main():
        response = EventSourceResponse(content, **kwargs)
        messages = []

        async def receive():
            await asyncio.Event().wait()

        async def send(message):
            messages.append(message)

        scope = {
            "type": "http",
            "asgi": {"spec_version": "2.4", "version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "path": "/",
            "raw_path": b"/",
            "query_string": b"",
            "headers": [],
            "server": ("testserver", 80),
            "client": ("testclient", 1234),
        }
        await asyncio.wait_for(response(scope, receive, send), timeout=10)
        return messages

    return asyncio.run(main())


def _body(messages):
    return b"".join(
        m.get("body", b"") for m in messages if m["type"] == "http.response.body"
    )


def test_response_bytearray_chunk_goes_out_verbatim():
    async def gen():
        yield bytearray(b"data: token\n\n")

    msgs = _run_response(gen())
    assert _body(msgs) == b"data: token\n\n"
    for m in msgs:
        if m["type"] == "http.response.body":
            assert type(m.get("body", b"")) is bytes


@pytest.mark.parametrize("sep", SEPS)
def test_response_bytearray_chunk_with_configured_sep(sep):
    async def gen():
        yield bytearray(b"data: a\n\n")
        yield bytearray(b"raw \xff bytes")

    msgs = _run_response(gen(), sep=sep)
    assert _body(msgs) == b"data: a\n\nraw \xff bytes"


def test_response_bytearray_reused_buffer():
    async def gen():
        buf = bytearray(b"data: one\n\n")
        yield buf
        buf.clear()
        buf.extend(b"data: two\n\n")
        yield buf
        buf.clear()

    msgs = _run_response(gen())
    assert _body(msgs) == b"data: one\n\ndata: two\n\n"


def test_response_mixed_chunks_unchanged():
    async def gen():
        yield b"data: b\n\n"
        yield "s"
        yield {"data": "d", "retry": 2}
        yield ServerSentEvent("e", retry=0)
        yield memoryview(b"data: m\n\n")

    msgs = _run_response(gen())
    assert _body(msgs) == (
        b"data: b\n\n"
        b"data: s\r\n\r\n"
        b"data: d\r\nretry: 2\r\n\r\n"
        b"data: e\r\nretry: 0\r\n\r\n"
        b"data: m\n\n"
    )


@pytest.mark.parametrize(
    "chunk, exc",
    [
        ({"data": "x", "retry": True}, TypeError),
        ({"data": "x", "retry": -1}, ValueError),
        (ServerSentEvent("x", retry=True), TypeError),
        (ServerSentEvent("x", retry=-1), ValueError),
    ],
)
def test_response_refuses_bad_retry(chunk, exc):
    async def gen():
        yield chunk

    with pytest.raises(Exception) as info:
        _run_response(gen())
    err = info.value
    found = [err]
    if hasattr(err, "exceptions"):
        stack = list(err.exceptions)
        found = []
        while stack:
            e = stack.pop()
            if hasattr(e, "exceptions"):
                stack.extend(e.exceptions)
            else:
                found.append(e)
    assert any(isinstance(e, exc) for e in found)
