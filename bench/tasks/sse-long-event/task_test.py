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


def test_long_event_is_delivered_with_its_neighbours():
    long = "x" * 600_000
    got = collect([b"data: a\n\n", b"data: " + long.encode() + b"\n\n", b"data: b\n\n"], 3)
    assert [e.data for e in got] == ["a", long, "b"]


def test_short_events():
    got = collect([b"data: a\n\ndata: b\n\n"], 2)
    assert [e.data for e in got] == ["a", "b"]
