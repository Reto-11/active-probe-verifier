import asyncio
import json
import random
import string

import pytest
from aiohttp import web
from aiohttp_sse_client import client as sse


async def _collect(writes, count, apart, **kwargs):
    async def handler(request):
        resp = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
        await resp.prepare(request)
        try:
            for part in writes:
                await resp.write(part)
                if apart:
                    await asyncio.sleep(0.01)
            await resp.write_eof()
        except Exception:
            pass
        return resp

    app = web.Application()
    app.router.add_get("/", handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    out = []
    try:
        async with sse.EventSource(f"http://127.0.0.1:{port}/", **kwargs) as source:
            for _ in range(count):
                out.append(await source.__anext__())
    finally:
        await runner.cleanup()
    return out


def collect(writes, count, apart=False, **kwargs):
    return asyncio.run(asyncio.wait_for(_collect(writes, count, apart, **kwargs), 25))


def rand_text(size, seed=1):
    rng = random.Random(seed)
    alphabet = string.ascii_letters + string.digits
    return "".join(rng.choices(alphabet, k=size))


def chunks(data, size):
    return [data[i:i + size] for i in range(0, len(data), size)]


# ---------- reported case and size variations ----------

def test_reported_case():
    long = "x" * 600_000
    got = collect([b"data: a\n\n", b"data: " + long.encode() + b"\n\n", b"data: b\n\n"], 3)
    assert [e.data for e in got] == ["a", long, "b"]


@pytest.mark.parametrize("size", [
    1, 100, 4095, 8190, 8191, 8192, 8193, 16384, 65535, 65536, 65537,
    131072, 262144, 600_000, 1_500_000,
])
def test_sizes_with_neighbours(size):
    long = rand_text(size, seed=size)
    got = collect(
        [b"data: before\n\n", b"data: " + long.encode() + b"\n\n", b"data: after\n\n"], 3)
    assert [e.data for e in got] == ["before", long, "after"]


@pytest.mark.parametrize("size", [8192, 70_000, 600_000])
def test_long_event_first_only(size):
    long = rand_text(size, seed=7)
    got = collect([b"data: " + long.encode() + b"\n\n"], 1)
    assert len(got) == 1
    assert got[0].data == long


def test_long_event_first_then_short():
    long = rand_text(600_000, seed=3)
    got = collect([b"data: " + long.encode() + b"\n\ndata: s\n\n"], 2)
    assert [e.data for e in got] == [long, "s"]


def test_long_event_last():
    long = rand_text(600_000, seed=4)
    got = collect([b"data: s\n\ndata: " + long.encode() + b"\n\n"], 2)
    assert [e.data for e in got] == ["s", long]


def test_very_large_event_ten_megabytes():
    long = rand_text(10_000_000, seed=5)
    got = collect([b"data: x\n\n", b"data: " + long.encode() + b"\n\n", b"data: y\n\n"], 3)
    assert got[0].data == "x"
    assert len(got[1].data) == len(long)
    assert got[1].data == long
    assert got[2].data == "y"


def test_json_document_roundtrip():
    doc = {"items": [{"id": i, "name": "item-%d" % i, "tags": ["a", "b"]}
                     for i in range(12000)]}
    text = json.dumps(doc)
    assert len(text) > 600_000
    got = collect([b"data: " + text.encode() + b"\n\n", b"data: {}\n\n"], 2)
    assert json.loads(got[0].data) == doc
    assert got[1].data == "{}"


# ---------- multiple long events ----------

def test_several_long_events_in_a_row():
    payloads = [rand_text(100_000 + i * 50_000, seed=i) for i in range(5)]
    writes = [b"data: " + p.encode() + b"\n\n" for p in payloads]
    got = collect(writes, 5)
    assert [e.data for e in got] == payloads


def test_alternating_short_and_long():
    longs = [rand_text(200_000, seed=i) for i in range(3)]
    writes = []
    expected = []
    for i, p in enumerate(longs):
        writes.append(("data: s%d\n\n" % i).encode())
        writes.append(b"data: " + p.encode() + b"\n\n")
        expected += ["s%d" % i, p]
    writes.append(b"data: end\n\n")
    expected.append("end")
    got = collect(writes, len(expected))
    assert [e.data for e in got] == expected


def test_all_in_one_write():
    long = rand_text(300_000, seed=9)
    blob = b"data: a\n\ndata: " + long.encode() + b"\n\ndata: b\n\n"
    got = collect([blob], 3)
    assert [e.data for e in got] == ["a", long, "b"]


# ---------- chunking of the transport ----------

@pytest.mark.parametrize("piece", [1000, 7919, 65536, 100_000])
def test_long_event_split_in_chunks(piece):
    long = rand_text(600_000, seed=11)
    blob = b"data: a\n\ndata: " + long.encode() + b"\n\ndata: b\n\n"
    got = collect(chunks(blob, piece), 3, apart=len(blob) // piece < 40)
    assert [e.data for e in got] == ["a", long, "b"]


def test_long_event_arrives_slowly_in_pieces():
    long = rand_text(400_000, seed=12)
    blob = b"data: a\n\ndata: " + long.encode() + b"\n\ndata: b\n\n"
    got = collect(chunks(blob, 50_000), 3, apart=True)
    assert [e.data for e in got] == ["a", long, "b"]


def test_terminating_newlines_in_separate_writes():
    long = rand_text(300_000, seed=13)
    got = collect([b"data: " + long.encode(), b"\n", b"\n", b"data: b\n\n"], 2, apart=True)
    assert [e.data for e in got] == [long, "b"]


def test_multibyte_characters_split_across_chunks():
    long = "é€😀" * 100_000  # > 600k bytes, multi-byte characters
    blob = b"data: a\n\ndata: " + long.encode("utf8") + b"\n\ndata: b\n\n"
    got = collect(chunks(blob, 33_331), 3, apart=True)
    assert [e.data for e in got] == ["a", long, "b"]


def test_multibyte_single_write():
    long = "日本語" * 150_000
    got = collect([b"data: " + long.encode("utf8") + b"\n\n", b"data: z\n\n"], 2)
    assert [e.data for e in got] == [long, "z"]


# ---------- line endings and field forms ----------

def test_crlf_line_endings_with_long_line():
    long = rand_text(600_000, seed=14)
    got = collect([b"data: a\r\n\r\ndata: " + long.encode() + b"\r\n\r\ndata: b\r\n\r\n"], 3)
    assert [e.data for e in got] == ["a", long, "b"]


def test_multiline_data_with_long_lines():
    l1 = rand_text(200_000, seed=15)
    l2 = rand_text(300_000, seed=16)
    blob = b"data: " + l1.encode() + b"\ndata: short\ndata: " + l2.encode() + b"\n\n"
    got = collect([blob, b"data: next\n\n"], 2)
    assert got[0].data == l1 + "\nshort\n" + l2
    assert got[1].data == "next"


def test_long_event_with_type_and_id():
    long = rand_text(600_000, seed=17)
    blob = b"event: big\nid: 42\ndata: " + long.encode() + b"\n\n"
    got = collect([blob, b"data: b\n\n"], 2)
    assert got[0].type == "big"
    assert got[0].message == "big"
    assert got[0].data == long
    assert got[0].last_event_id == "42"
    assert got[1].data == "b"
    assert got[1].type is None
    assert got[1].last_event_id == "42"


def test_origin_set_on_long_event():
    long = rand_text(300_000, seed=18)
    got = collect([b"data: " + long.encode() + b"\n\n"], 1)
    assert got[0].origin.startswith("http://127.0.0.1:")


def test_long_data_without_space_after_colon():
    long = rand_text(300_000, seed=19)
    got = collect([b"data:" + long.encode() + b"\n\n", b"data: b\n\n"], 2)
    assert [e.data for e in got] == [long, "b"]


def test_long_comment_line_is_ignored():
    comment = rand_text(600_000, seed=20)
    blob = b"data: a\n\n:" + comment.encode() + b"\ndata: b\n\n"
    got = collect([blob], 2)
    assert [e.data for e in got] == ["a", "b"]


def test_long_unknown_field_is_ignored():
    junk = rand_text(600_000, seed=21)
    blob = b"foo: " + junk.encode() + b"\ndata: a\n\ndata: b\n\n"
    got = collect([blob], 2)
    assert [e.data for e in got] == ["a", "b"]


def test_long_event_type_value():
    etype = rand_text(100_000, seed=22)
    blob = b"event: " + etype.encode() + b"\ndata: a\n\n"
    got = collect([blob, b"data: b\n\n"], 2)
    assert got[0].type == etype
    assert got[0].data == "a"
    assert got[1].data == "b"


def test_long_id_value():
    ident = rand_text(100_000, seed=23)
    blob = b"id: " + ident.encode() + b"\ndata: a\n\n"
    got = collect([blob], 1)
    assert got[0].last_event_id == ident
    assert got[0].data == "a"


def test_long_line_with_colons_inside():
    long = ("key:value," * 70_000)
    got = collect([b"data: " + long.encode() + b"\n\n", b"data: b\n\n"], 2)
    assert [e.data for e in got] == [long, "b"]


def test_long_data_with_trailing_spaces_preserved():
    long = rand_text(200_000, seed=24) + "   "
    got = collect([b"data: " + long.encode() + b"\n\n"], 1)
    assert got[0].data == long


# ---------- callbacks ----------

def test_on_message_callback_receives_long_event():
    long = rand_text(600_000, seed=25)
    seen = []
    got = collect([b"data: a\n\ndata: " + long.encode() + b"\n\ndata: b\n\n"], 3,
                  on_message=seen.append)
    assert [e.data for e in seen] == ["a", long, "b"]
    assert [e.data for e in got] == ["a", long, "b"]


def test_on_error_not_called_for_long_event():
    errors = []
    long = rand_text(600_000, seed=26)
    got = collect([b"data: " + long.encode() + b"\n\n", b"data: b\n\n"], 2,
                  on_error=lambda: errors.append(1))
    assert [e.data for e in got] == [long, "b"]
    assert errors == []


# ---------- unchanged behaviour ----------

def test_short_events():
    got = collect([b"data: a\n\ndata: b\n\n"], 2)
    assert [e.data for e in got] == ["a", "b"]


def test_short_events_in_separate_writes():
    got = collect([b"data: a\n\n", b"data: b\n\n", b"data: c\n\n"], 3, apart=True)
    assert [e.data for e in got] == ["a", "b", "c"]


def test_comments_and_empty_events_ignored():
    got = collect([b": hello\n\n\n\ndata: a\n\n: another\ndata: b\n\n"], 2)
    assert [e.data for e in got] == ["a", "b"]


def test_multiline_short_data():
    got = collect([b"data: one\ndata: two\n\n"], 1)
    assert got[0].data == "one\ntwo"


def test_event_type_and_id_short():
    got = collect([b"event: ping\nid: 7\ndata: x\n\ndata: y\n\n"], 2)
    assert got[0].type == "ping"
    assert got[0].message == "ping"
    assert got[0].last_event_id == "7"
    assert got[1].type is None
    assert got[1].last_event_id == "7"


def test_field_without_colon_and_empty_data():
    got = collect([b"data\n\ndata: a\n\n"], 1)
    # an event whose data is empty is not dispatched
    assert got[0].data == "a"


def test_utf8_short_data():
    got = collect(["data: héllo €😀\n\n".encode("utf8")], 1)
    assert got[0].data == "héllo €😀"


def test_data_leading_spaces_after_colon_stripped():
    got = collect([b"data:    spaced\n\n"], 1)
    assert got[0].data == "spaced"


def test_event_is_frozen_message_event():
    got = collect([b"data: a\n\n"], 1)
    assert isinstance(got[0], sse.MessageEvent)
    with pytest.raises(Exception):
        got[0].data = "other"
