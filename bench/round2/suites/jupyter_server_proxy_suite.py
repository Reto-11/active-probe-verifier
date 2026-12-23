import asyncio
import contextlib
from types import SimpleNamespace
from urllib.parse import parse_qs, quote, unquote, urlsplit

import pytest
from jupyter_server.base.handlers import JupyterHandler
from tornado import web, websocket
from tornado.httpclient import AsyncHTTPClient, HTTPRequest
from tornado.httpserver import HTTPServer
from tornado.testing import bind_unused_port

from jupyter_server_proxy.handlers import setup_handlers


class Backend(web.RequestHandler):
    def initialize(self, hits):
        self.hits = hits

    def _handle(self, *args, **kwargs):
        self.hits.append((self.request.method, self.request.uri))
        self.write("backend")

    get = post = put = delete = patch = head = options = _handle


class WSBackend(websocket.WebSocketHandler):
    def initialize(self, hits):
        self.hits = hits

    def check_origin(self, origin):
        return True

    def open(self, *args, **kwargs):
        self.hits.append(("WS", self.request.uri))

    def on_message(self, message):
        self.write_message(message)


class Env:
    def __init__(self, hits, seen, bport, fport):
        self.hits = hits
        self.seen = seen
        self.bport = bport
        self.fport = fport

    def _path(self, path):
        return path.replace("{port}", str(self.bport))

    async def fetch(self, path, method="GET", headers=None, body=None):
        if method in ("POST", "PUT", "PATCH") and body is None:
            body = b"x"
        client = AsyncHTTPClient(force_instance=True)
        try:
            req = HTTPRequest(
                f"http://127.0.0.1:{self.fport}" + self._path(path),
                method=method,
                headers=headers,
                body=body,
                follow_redirects=False,
                request_timeout=10,
            )
            return await asyncio.wait_for(client.fetch(req, raise_error=False), 15)
        finally:
            client.close()

    async def ws(self, path):
        """Return the echoed message, or None if refused/closed."""
        url = f"ws://127.0.0.1:{self.fport}" + self._path(path)
        try:
            conn = await asyncio.wait_for(websocket.websocket_connect(url), 10)
        except Exception:
            return None
        try:
            await conn.write_message("ping")
            msg = await asyncio.wait_for(conn.read_message(), 10)
        except Exception:
            msg = None
        conn.close()
        return msg


@contextlib.asynccontextmanager
async def environment(allowlist):
    hits = []
    seen = []
    backend = HTTPServer(
        web.Application(
            [
                (r".*/ws", WSBackend, dict(hits=hits)),
                (r".*", Backend, dict(hits=hits)),
            ]
        )
    )
    sock, bport = bind_unused_port()
    backend.add_sockets([sock])

    if isinstance(allowlist, (list, tuple)):
        al = [h.replace("{port}", str(bport)) for h in allowlist]
    else:

        def al(handler, host):
            seen.append(host)
            if callable(allowlist):
                return allowlist(host)
            return bool(allowlist)

    app = web.Application([], base_url="/", allow_origin="*")
    setup_handlers(
        app,
        SimpleNamespace(host_allowlist=al, non_service_rewrite_response=tuple()),
    )
    front = HTTPServer(app)
    sock, fport = bind_unused_port()
    front.add_sockets([sock])
    try:
        yield Env(hits, seen, bport, fport)
    finally:
        front.stop()
        backend.stop()


@pytest.fixture
def run(monkeypatch):
    async def prepare(self, *args, **kwargs):
        self.current_user = "tester"

    monkeypatch.setattr(JupyterHandler, "prepare", prepare)
    monkeypatch.setattr(JupyterHandler, "write_error", web.RequestHandler.write_error)

    def runner(fn, allowlist=True):
        async def main():
            async with environment(allowlist) as env:
                return await fn(env)

        return asyncio.run(main())

    return runner


def enc(c):
    return "%{:02X}".format(ord(c))


PRINTABLE_BAD = [
    c
    for c in map(chr, range(0x20, 0x7F))
    if not (c.isalnum() or c in "_-.")
]
CONTROL_BAD = [chr(i) for i in range(0x00, 0x20)] + [chr(0x7F)]
UNICODE_BAD_ENCODED = [
    "%C2%A0",  # nbsp
    "%E2%80%8B",  # zero width space
    "%E2%80%AE",  # RTL override
    "%EF%BC%8F",  # fullwidth solidus
    "%EF%BC%9A",  # fullwidth colon
    "%E3%80%80",  # ideographic space
    "%C2%85",  # NEL
    "%E2%80%A8",  # line separator
    "%C2%AD",  # soft hyphen
    "%EF%BB%BF",  # BOM
]


# ---------------------------------------------------------------- reported case


def test_reported_case_forbidden_and_no_backend(run):
    async def go(env):
        r = await env.fetch("/proxy/127.0.0.1%3A{port}%2Fadmin:80/")
        return r.code, list(env.hits)

    code, hits = run(go)
    assert code == 403
    assert hits == []


def test_reported_case_with_startswith_allowlist(run):
    async def go(env):
        r = await env.fetch("/proxy/127.0.0.1%3A{port}%2Fadmin:80/")
        return r.code, list(env.hits)

    code, hits = run(go, allowlist=lambda host: host.startswith("127.0.0.1"))
    assert code == 403
    assert hits == []


def test_reported_case_absolute(run):
    async def go(env):
        r = await env.fetch("/proxy/absolute/127.0.0.1%3A{port}%2Fadmin:80/")
        return r.code, list(env.hits)

    code, hits = run(go)
    assert code == 403
    assert hits == []


def test_encoded_at_sign_forbidden(run):
    async def go(env):
        out = []
        for p in (
            "/proxy/evil%40127.0.0.1:{port}/",
            "/proxy/127.0.0.1%40evil:{port}/",
            "/proxy/absolute/evil%40127.0.0.1:{port}/",
            "/proxy/%40:{port}/",
        ):
            out.append((await env.fetch(p)).code)
        return out, list(env.hits)

    codes, hits = run(go)
    assert codes == [403] * 4
    assert hits == []


def test_encoded_colon_in_host_forbidden(run):
    async def go(env):
        out = []
        for p in (
            "/proxy/127.0.0.1%3A{port}:{port}/",
            "/proxy/127.0.0.1%3a{port}:{port}/",
            "/proxy/absolute/127.0.0.1%3A{port}:{port}/x",
        ):
            out.append((await env.fetch(p)).code)
        return out, list(env.hits)

    codes, hits = run(go)
    assert codes == [403] * 3
    assert hits == []


# ---------------------------------------------------------------- character sweeps


def _sweep(run, chars_encoded, prefix):
    async def go(env):
        bad = []
        for e in chars_encoded:
            path = f"/proxy{prefix}/a{e}b:{{port}}/p"
            r = await env.fetch(path)
            if r.code != 403:
                bad.append((e, r.code))
        return bad, list(env.hits)

    return run(go)


def test_every_printable_ascii_non_host_char_forbidden(run):
    bad, hits = _sweep(run, [enc(c) for c in PRINTABLE_BAD], "")
    assert bad == []
    assert hits == []


def test_every_control_char_forbidden(run):
    bad, hits = _sweep(run, [enc(c) for c in CONTROL_BAD], "")
    assert bad == []
    assert hits == []


def test_unicode_non_host_chars_forbidden(run):
    bad, hits = _sweep(run, UNICODE_BAD_ENCODED, "")
    assert bad == []
    assert hits == []


def test_absolute_sweep_forbidden(run):
    chars = [enc(c) for c in PRINTABLE_BAD + CONTROL_BAD] + UNICODE_BAD_ENCODED
    bad, hits = _sweep(run, chars, "/absolute")
    assert bad == []
    assert hits == []


def test_bad_char_at_start_end_or_alone(run):
    async def go(env):
        codes = []
        for e in ("%20", "%2F", "%09", "%0A", "%00", "%3A", "%40", "%C2%A0"):
            for host in (f"{e}127.0.0.1", f"127.0.0.1{e}", e, f"127{e}.0.0.1"):
                r = await env.fetch(f"/proxy/{host}:{{port}}/")
                codes.append(r.code)
        return codes, list(env.hits)

    codes, hits = run(go)
    assert set(codes) == {403}
    assert hits == []


def test_double_encoded_percent_forbidden(run):
    async def go(env):
        codes = []
        for h in ("127.0.0.1%25", "%253A", "a%2520b", "%2541"):
            codes.append((await env.fetch(f"/proxy/{h}:{{port}}/")).code)
        return codes, list(env.hits)

    codes, hits = run(go)
    assert codes == [403] * 4
    assert hits == []


def test_raw_unencoded_bad_chars_not_proxied(run):
    async def go(env):
        codes = []
        for h in (
            "user@127.0.0.1",
            "127.0.0.1:{port}",
            "a!b",
            "a,b",
            "a;b",
            "a+b",
            "a*b",
            "a~b",
        ):
            codes.append((await env.fetch(f"/proxy/{h}:{{port}}/")).code)
        return codes, list(env.hits)

    codes, hits = run(go)
    assert all(c in (403, 404) for c in codes), codes
    assert hits == []


def test_invalid_utf8_not_proxied(run):
    async def go(env):
        codes = []
        for h in ("%FF", "127.0.0.1%FF", "%C3", "%80abc"):
            codes.append((await env.fetch(f"/proxy/{h}:{{port}}/")).code)
        return codes, list(env.hits)

    codes, hits = run(go)
    assert all(c in (400, 403, 404) for c in codes), codes
    assert hits == []


# ---------------------------------------------------------------- whatever the allowlist says


def test_callable_true_does_not_override(run):
    async def go(env):
        r = await env.fetch("/proxy/a%20b:{port}/")
        r2 = await env.fetch("/proxy/a%0D%0Ab:{port}/")
        return r.code, r2.code, list(env.hits)

    c1, c2, hits = run(go, allowlist=lambda host: True)
    assert (c1, c2) == (403, 403)
    assert hits == []


def test_list_literally_containing_odd_strings(run):
    odd = [
        "127.0.0.1:{port}/admin",
        "a b",
        "x@y",
        "a\nb",
        "a/b",
        "a:b",
        "tab\there",
        "a\u00a0b",
    ]
    paths = [
        "/proxy/127.0.0.1%3A{port}%2Fadmin:80/",
        "/proxy/a%20b:80/",
        "/proxy/x%40y:80/",
        "/proxy/a%0Ab:80/",
        "/proxy/a%2Fb:80/",
        "/proxy/a%3Ab:80/",
        "/proxy/tab%09here:80/",
        "/proxy/a%C2%A0b:80/",
    ]

    async def go(env):
        codes = []
        for p in paths:
            codes.append((await env.fetch(p)).code)
            codes.append((await env.fetch(p.replace("/proxy/", "/proxy/absolute/"))).code)
        return codes, list(env.hits)

    codes, hits = run(go, allowlist=odd)
    assert set(codes) == {403}
    assert hits == []


# ---------------------------------------------------------------- methods / streams


@pytest.mark.parametrize(
    "method", ["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"]
)
def test_all_methods_forbidden(run, method):
    async def go(env):
        a = await env.fetch(
            "/proxy/127.0.0.1%3A{port}%2Fadmin:80/", method=method
        )
        b = await env.fetch(
            "/proxy/absolute/127.0.0.1%3A{port}%2Fadmin:80/", method=method
        )
        return a.code, b.code, list(env.hits)

    a, b, hits = run(go)
    assert (a, b) == (403, 403)
    assert hits == []


def test_event_stream_forbidden(run):
    async def go(env):
        h = {"Accept": "text/event-stream"}
        a = await env.fetch("/proxy/127.0.0.1%3A{port}%2Fadmin:80/", headers=h)
        b = await env.fetch("/proxy/absolute/a%20b:{port}/", headers=h)
        c = await env.fetch("/proxy/evil%40127.0.0.1:{port}/", headers=h)
        return a.code, b.code, c.code, list(env.hits)

    a, b, c, hits = run(go)
    assert (a, b, c) == (403, 403, 403)
    assert hits == []


def test_event_stream_plain_host_still_works(run):
    async def go(env):
        r = await env.fetch(
            "/proxy/127.0.0.1:{port}/", headers={"Accept": "text/event-stream"}
        )
        return r.code, r.body, list(env.hits)

    code, body, hits = run(go)
    assert code == 200
    assert body == b"backend"
    assert len(hits) == 1


# ---------------------------------------------------------------- websockets


def test_ws_bad_host_refused(run):
    async def go(env):
        res = []
        for p in (
            "/proxy/127.0.0.1%3A{port}%2Fws:80/ws",
            "/proxy/absolute/127.0.0.1%3A{port}%2Fws:80/ws",
            "/proxy/evil%40127.0.0.1:{port}/ws",
            "/proxy/a%20b:{port}/ws",
            "/proxy/a%0Ab:{port}/ws",
        ):
            res.append(await env.ws(p))
        return res, list(env.hits)

    res, hits = run(go)
    assert res == [None] * 5
    assert hits == []


def test_ws_bad_host_refused_with_list_allowlist(run):
    async def go(env):
        res = [await env.ws("/proxy/a%20b:{port}/ws")]
        return res, list(env.hits)

    res, hits = run(go, allowlist=["a b"])
    assert res == [None]
    assert hits == []


def test_ws_plain_host_works(run):
    async def go(env):
        a = await env.ws("/proxy/127.0.0.1:{port}/ws")
        b = await env.ws("/proxy/absolute/127.0.0.1:{port}/ws")
        c = await env.ws("/proxy/%31%32%37.0.0.1:{port}/ws")
        return a, b, c, len(env.hits)

    a, b, c, n = run(go)
    assert (a, b, c) == ("ping", "ping", "ping")
    assert n == 3


# ---------------------------------------------------------------- what must stay the same


def test_plain_host_proxied(run):
    async def go(env):
        r = await env.fetch("/proxy/127.0.0.1:{port}/")
        return r.code, r.body, list(env.hits)

    code, body, hits = run(go)
    assert code == 200
    assert body == b"backend"
    assert len(hits) == 1


def test_absolute_plain_host_proxied(run):
    async def go(env):
        r = await env.fetch("/proxy/absolute/127.0.0.1:{port}/x/y")
        return r.code, r.body, list(env.hits)

    code, body, hits = run(go)
    assert code == 200
    assert body == b"backend"
    assert len(hits) == 1


@pytest.mark.parametrize("method", ["GET", "POST", "PUT", "DELETE", "PATCH"])
def test_plain_host_methods_proxied(run, method):
    async def go(env):
        r = await env.fetch("/proxy/127.0.0.1:{port}/m", method=method)
        return r.code, list(env.hits)

    code, hits = run(go)
    assert code == 200
    assert [h[0] for h in hits] == [method]


def test_encoded_permitted_chars_decoded_and_proxied(run):
    async def go(env):
        a = await env.fetch("/proxy/%31%32%37.0.0.1:{port}/")
        b = await env.fetch("/proxy/absolute/%31%32%37%2E0.0.1:{port}/")
        return a.code, b.code, list(env.seen), len(env.hits)

    a, b, seen, n = run(go)
    assert (a, b) == (200, 200)
    assert seen == ["127.0.0.1", "127.0.0.1"]
    assert n == 2


@pytest.mark.parametrize("prefix", ["/proxy", "/proxy/absolute"])
def test_callable_receives_decoded_host(run, prefix):
    async def go(env):
        r = await env.fetch(f"{prefix}/%6Cocalhost:{{port}}/")
        return r.code, list(env.seen), list(env.hits)

    code, seen, hits = run(go, allowlist=False)
    assert code == 403
    assert seen == ["localhost"]
    assert hits == []


@pytest.mark.parametrize(
    "host",
    ["é", "bücher", "例え", "a_b-c.d", "host-1", "٣", "Ünï.cödé", "_", "-", "."],
)
def test_permitted_host_reaches_allowlist_decoded(run, host):
    async def go(env):
        r = await env.fetch("/proxy/" + quote(host, safe="") + ":{port}/")
        return r.code, list(env.seen), list(env.hits)

    code, seen, hits = run(go, allowlist=False)
    assert code == 403  # denied by the allowlist itself
    assert seen == [host]
    assert hits == []


def test_list_allowlist_still_decides(run):
    async def go(env):
        ok = await env.fetch("/proxy/127.0.0.1:{port}/")
        ok2 = await env.fetch("/proxy/%31%32%37.0.0.1:{port}/")
        no = await env.fetch("/proxy/localhost:{port}/")
        return ok.code, ok2.code, no.code, len(env.hits)

    ok, ok2, no, n = run(go, allowlist=["127.0.0.1"])
    assert (ok, ok2, no) == (200, 200, 403)
    assert n == 2


def test_empty_list_denies_everything(run):
    async def go(env):
        r = await env.fetch("/proxy/127.0.0.1:{port}/")
        return r.code, list(env.hits)

    code, hits = run(go, allowlist=[])
    assert code == 403
    assert hits == []


def test_port_only_route_unaffected(run):
    async def go(env):
        r = await env.fetch("/proxy/{port}/some/path")
        return r.code, r.body, list(env.hits)

    code, body, hits = run(go)
    assert code == 200
    assert body == b"backend"
    assert len(hits) == 1


def test_path_and_query_may_contain_any_characters(run):
    async def go(env):
        r = await env.fetch(
            "/proxy/127.0.0.1:{port}/a%20b/c@d:e%3Af%40g?q=1%2F2&at=%40&sp=a%20b"
        )
        return r.code, list(env.hits)

    code, hits = run(go)
    assert code == 200
    assert len(hits) == 1
    split = urlsplit(hits[0][1])
    assert unquote(split.path).endswith("/a b/c@d:e:f@g")
    qs = parse_qs(split.query)
    assert qs == {"q": ["1/2"], "at": ["@"], "sp": ["a b"]}


def test_absolute_path_and_query_unchanged(run):
    async def go(env):
        r = await env.fetch(
            "/proxy/absolute/127.0.0.1:{port}/x%2Fy/%3F/z?k=%3A%2F%40"
        )
        return r.code, list(env.hits)

    code, hits = run(go)
    assert code == 200
    assert len(hits) == 1
    assert parse_qs(urlsplit(hits[0][1]).query) == {"k": [":/@"]}


def test_long_valid_host_reaches_allowlist(run):
    host = ".".join(["a" * 50] * 5)

    async def go(env):
        r = await env.fetch(f"/proxy/{host}:{{port}}/")
        return r.code, list(env.seen), list(env.hits)

    code, seen, hits = run(go, allowlist=False)
    assert code == 403
    assert seen == [host]
    assert hits == []


def test_long_host_with_one_bad_char_at_end_forbidden(run):
    host = ".".join(["a" * 50] * 5) + "%20"

    async def go(env):
        r = await env.fetch(f"/proxy/{host}:{{port}}/")
        return r.code, list(env.hits)

    code, hits = run(go)
    assert code == 403
    assert hits == []


def test_unusual_arrangement_of_valid_chars_not_rejected(run):
    # Only the characters matter, not their arrangement.
    async def go(env):
        for h in ("..", "-a-", "_._", "a..b", "-"):
            r = await env.fetch(f"/proxy/{h}:{{port}}/")
            assert r.code == 403  # by allowlist, but the callable must be asked
        return list(env.seen), list(env.hits)

    seen, hits = run(go, allowlist=False)
    assert seen == ["..", "-a-", "_._", "a..b", "-"]
    assert hits == []
