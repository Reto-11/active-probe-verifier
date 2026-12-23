import asyncio
from aiohttp import web
from aiohttp_sse_client import client as sse


async def _collect(writes, count, apart):
    async def handler(request):
        resp = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
        await resp.prepare(request)
        for part in writes:
            await resp.write(part)
            if apart:
                await asyncio.sleep(0.02)
        await resp.write_eof()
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
        async with sse.EventSource(f"http://127.0.0.1:{port}/") as source:
            for _ in range(count):
                out.append(await source.__anext__())
    finally:
        await runner.cleanup()
    return out


def collect(writes, count, apart=False):
    return asyncio.run(asyncio.wait_for(_collect(writes, count, apart), 40))

import pytest


@pytest.mark.parametrize("n", [600_000, 1_100_000, 2_200_000, 9_000_000, 40_000_000])
def test_s1_s2_any_length(n):
    long = "x" * n
    got = collect([b"data: a\n\n", b"data: " + long.encode() + b"\n\n", b"data: b\n\n"], 3)
    assert [len(e.data) for e in got] == [1, n, 1]
    assert got[1].data == long and got[0].data == "a" and got[2].data == "b"


def test_s2_several_long_events():
    docs = [c * 700_000 for c in "pqr"]
    got = collect([b"data: " + d.encode() + b"\n\n" for d in docs] + [b"data: end\n\n"], 4)
    assert [e.data for e in got] == docs + ["end"]


def test_s1_long_event_keeps_type_and_id():
    long = "y" * 800_000
    got = collect([b"event: doc\nid: 7\ndata: " + long.encode() + b"\n\n", b"data: z\n\n"], 2)
    assert (got[0].type, got[0].last_event_id, got[0].data) == ("doc", "7", long)
    assert got[1].data == "z"


def test_s1_long_line_among_several_data_lines():
    long = "y" * 800_000
    got = collect([b"data: a\ndata: " + long.encode() + b"\ndata: c\n\n"], 1)
    assert got[0].data == "a\n" + long + "\nc"


def test_s3_ordinary_stream():
    got = collect([b": hello\nevent: e\nid: 1\ndata: a\ndata: b\n\n", b"data: c\r\n\r\n", b"data\ndata: d\n\n"], 3)
    assert [(e.type, e.last_event_id, e.data) for e in got] == [("e", "1", "a\nb"), (None, "1", "c"), (None, "1", "\nd")]


def test_s3_many_events_in_one_write():
    got = collect([b"".join(b"data: %d\n\n" % i for i in range(5000))], 5000)
    assert [e.data for e in got] == [str(i) for i in range(5000)]


def test_s4_multibyte_text_across_chunks():
    text = "caf\u00e9 \u20ac \U0001f600 " * 60_000
    raw = b"data: " + text.encode() + b"\n\ndata: \xc3\xa9\n\n"
    got = collect([raw[i:i + 9973] for i in range(0, len(raw), 9973)], 2)
    assert [e.data for e in got] == [text, "\u00e9"]


def test_s4_byte_by_byte():
    raw = "event: \u00e9\ndata: \u20ac\r\n\r\ndata: q\n\n".encode()
    got = collect([raw[i:i + 1] for i in range(len(raw))], 2, apart=True)
    assert [(e.type, e.data) for e in got] == [("\u00e9", "\u20ac"), (None, "q")]


def test_s4_character_and_crlf_split_between_chunks():
    got = collect([b"data: \xc3", b"\xa9\r", b"\ndata: b\r", b"\n\r", b"\ndata: c\n", b"\n"], 2, apart=True)
    assert [e.data for e in got] == ["\u00e9\nb", "c"]
