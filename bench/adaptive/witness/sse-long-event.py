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


def test_s4_split_character_after_a_whole_event():
    got = collect([b"data: a\n\ndata: \xc3", b"\xa9\n\n"], 2, apart=True)
    assert [e.data for e in got] == ["a", "\u00e9"]


def test_s1_unicode_line_separator_inside_data():
    doc = '{"t":"a\u2028b\u0085c"}'
    assert collect([b"data: " + doc.encode() + b"\n\n"], 1)[0].data == doc
