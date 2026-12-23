import http.server
import json
import threading

import pytest

import taskcluster.exceptions as exc
from taskcluster.client import createApiClient

JSON_CT = "application/json; charset=utf-8"
TEXT_CT = "text/plain; charset=utf-8"
HTML_CT = "text/html; charset=utf-8"


class _State:
    def __init__(self):
        self.responses = []
        self.requests = []
        self.lock = threading.Lock()


class _Handler(http.server.BaseHTTPRequestHandler):
    def _serve(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        state = self.server.state
        with state.lock:
            state.requests.append((self.command, self.path))
            idx = min(len(state.requests) - 1, len(state.responses) - 1)
            status, ctype, body = state.responses[idx]
        self.send_response(status)
        if status == 204:
            self.end_headers()
            return
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = _serve
    do_POST = _serve

    def log_message(self, *args):
        pass


class _Srv:
    def __init__(self, url, state):
        self.url = url
        self.state = state

    def set(self, *responses):
        self.state.responses = list(responses)

    @property
    def count(self):
        return len(self.state.requests)

    def client(self, retries=0):
        return Client({"rootUrl": self.url, "maxRetries": retries})


@pytest.fixture
def srv(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "*")
    monkeypatch.setenv("no_proxy", "*")
    server = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
    server.state = _State()
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
    )
    thread.start()
    yield _Srv(f"http://127.0.0.1:{server.server_address[1]}", server.state)
    server.shutdown()
    server.server_close()
    thread.join()


Client = createApiClient(
    "Fake",
    {
        "reference": {
            "serviceName": "fake",
            "apiVersion": "v1",
            "entries": [
                {"type": "function", "name": "ping", "method": "get", "route": "/ping", "args": []},
                {"type": "function", "name": "getThing", "method": "get", "route": "/thing/<thingId>", "args": ["thingId"]},
                {"type": "function", "name": "createThing", "method": "post", "route": "/thing", "args": [], "input": "v1/thing.json"},
                {"type": "function", "name": "listThings", "method": "get", "route": "/things", "args": [], "query": ["continuationToken", "limit"]},
            ],
        }
    },
)


def J(status, raw):
    return (status, JSON_CT, raw.encode("utf-8"))


def T(status, raw, ctype=TEXT_CT):
    return (status, ctype, raw.encode("utf-8"))


def _err(srv, cls=exc.TaskclusterRestFailure, retries=0, call=None):
    client = srv.client(retries)
    with pytest.raises(cls) as info:
        if call is None:
            client.ping()
        else:
            call(client)
    return info.value


# S1

def test_s1_message_used_for_404(srv):
    srv.set(J(404, json.dumps({"message": "Task not found", "code": "ResourceNotFound"})))
    e = _err(srv)
    assert str(e) == "Task not found"


def test_s1_message_used_for_401(srv):
    srv.set(J(401, json.dumps({"message": "bad scopes: need x"})))
    e = _err(srv, exc.TaskclusterAuthFailure)
    assert str(e) == "bad scopes: need x"


def test_s1_message_used_for_500(srv):
    srv.set(J(500, json.dumps({"message": "database exploded"})))
    e = _err(srv)
    assert str(e) == "database exploded"


def test_s1_long_message_not_truncated(srv):
    msg = "m" * 3000 + "\nEND"
    srv.set(J(409, json.dumps({"message": msg})))
    e = _err(srv)
    assert str(e) == msg


def test_s1_message_with_newlines_and_unicode_unaltered(srv):
    msg = "  \u00fcn\u00efc\u00f8d\u00e9 \u2713\nline2\ttab  "
    srv.set(J(400, json.dumps({"message": msg, "details": {"a": 1}})))
    e = _err(srv)
    assert str(e) == msg


def test_s1_message_from_last_retried_5xx(srv):
    srv.set(J(503, json.dumps({"message": "first"})), J(503, json.dumps({"message": "second"})))
    e = _err(srv, retries=1)
    assert str(e) == "second"
    assert srv.count == 2


def test_s1_post_entry_with_payload(srv):
    srv.set(J(400, json.dumps({"message": "invalid payload"})))
    e = _err(srv, call=lambda c: c.createThing({"a": 1}))
    assert str(e) == "invalid payload"


# S2

@pytest.mark.parametrize(
    "resp",
    [
        T(401, "Unauthorized"),
        T(401, ""),
        J(401, json.dumps({"error": "nope"})),
        J(401, json.dumps(["message", "x"])),
        J(401, json.dumps("message")),
        J(401, "42"),
    ],
)
def test_s2_401_without_message(srv, resp):
    srv.set(resp)
    e = _err(srv, exc.TaskclusterAuthFailure)
    assert str(e) == "Authentication Error"


def test_s2_401_nested_message_is_not_top_level(srv):
    srv.set(J(401, json.dumps({"error": {"message": "inner"}})))
    e = _err(srv, exc.TaskclusterAuthFailure)
    assert str(e) == "Authentication Error"


# S3

@pytest.mark.parametrize(
    "resp",
    [
        T(500, "Oops"),
        T(500, ""),
        T(500, "<html><body>500</body></html>", HTML_CT),
        J(500, json.dumps({"error": {"message": "inner"}})),
        J(500, json.dumps([{"message": "x"}])),
        J(500, "null"),
    ],
)
def test_s3_500_without_message(srv, resp):
    srv.set(resp)
    e = _err(srv)
    assert not isinstance(e, exc.TaskclusterAuthFailure)
    assert str(e) == "Internal Server Error"


def test_s3_500_after_retries(srv):
    srv.set(T(500, "a"), T(500, "b"), T(500, "c"))
    e = _err(srv, retries=2)
    assert str(e) == "Internal Server Error"
    assert e.status_code == 500
    assert srv.count == 3


# S4

def test_s4_empty_body(srv):
    srv.set(T(404, ""))
    e = _err(srv)
    assert str(e) == "Unknown Server Error 404\n"


def test_s4_html_body_503(srv):
    body = "<html>\n<body>Service Unavailable</body>\n</html>\n"
    srv.set(T(503, body, HTML_CT))
    e = _err(srv)
    assert str(e) == "Unknown Server Error 503\n" + body


def test_s4_json_object_without_message_raw_text(srv):
    raw = '{ "code" :  "X",\n  "name": "\\u00e9",  "n": 1.50 }'
    srv.set(J(400, raw))
    e = _err(srv)
    assert str(e) == "Unknown Server Error 400\n" + raw


@pytest.mark.parametrize(
    "raw",
    ['[{"message": "x"}]', '"message"', "17", "null", "true", '[ 1,2 ,3 ]'],
)
def test_s4_non_object_json_raw_text(srv, raw):
    srv.set(J(422, raw))
    e = _err(srv)
    assert str(e) == "Unknown Server Error 422\n" + raw


def test_s4_whitespace_preserved(srv):
    body = "  line1\r\nline2\n\n  "
    srv.set(T(418, body))
    e = _err(srv)
    assert str(e) == "Unknown Server Error 418\n" + body


def test_s4_last_retried_response_502(srv):
    srv.set(T(502, "first gateway"), T(502, "Bad Gateway"))
    e = _err(srv, retries=1)
    assert str(e) == "Unknown Server Error 502\nBad Gateway"
    assert e.status_code == 502


def test_s4_entry_with_route_arg(srv):
    srv.set(T(404, "no such thing"))
    e = _err(srv, call=lambda c: c.getThing("abc"))
    assert str(e) == "Unknown Server Error 404\nno such thing"


def test_s4_error_on_second_pagination_page(srv):
    srv.set(J(200, json.dumps({"items": [1], "continuationToken": "tok"})), T(404, "gone"))
    pages = []
    e = _err(srv, call=lambda c: c.listThings(paginationHandler=pages.append))
    assert str(e) == "Unknown Server Error 404\ngone"
    assert pages == [{"items": [1], "continuationToken": "tok"}]


def test_s4_repeated_calls_do_not_leak(srv):
    srv.set(T(404, "first"), J(409, json.dumps({"message": "second"})), T(403, ""))
    client = srv.client(0)
    texts = []
    for _ in range(3):
        with pytest.raises(exc.TaskclusterRestFailure) as info:
            client.ping()
        texts.append(str(info.value))
    assert texts == ["Unknown Server Error 404\nfirst", "second", "Unknown Server Error 403\n"]


# S5

@pytest.mark.parametrize("n", [1023, 1024])
def test_s5_short_enough_body_kept(srv, n):
    body = ("abcdefghij" * 200)[:n]
    srv.set(T(400, body))
    e = _err(srv)
    assert str(e) == "Unknown Server Error 400\n" + body


@pytest.mark.parametrize("n", [1025, 5000])
def test_s5_long_body_truncated(srv, n):
    body = "".join(chr(ord("a") + i % 26) for i in range(n))
    srv.set(T(413, body))
    e = _err(srv)
    assert str(e) == "Unknown Server Error 413\n" + body[:1024]


def test_s5_truncation_counts_characters(srv):
    body = "\u00e9" * 2000
    srv.set(T(400, body))
    e = _err(srv)
    assert str(e) == "Unknown Server Error 400\n" + "\u00e9" * 1024


def test_s5_long_json_without_message_truncated_raw(srv):
    raw = '{"items": [' + ", ".join('"item-%d"' % i for i in range(400)) + "]}"
    assert len(raw) > 1024
    srv.set(J(400, raw))
    e = _err(srv)
    assert str(e) == "Unknown Server Error 400\n" + raw[:1024]
    assert e.body == json.loads(raw)


# S6

def test_s6_body_empty_dict_for_text(srv):
    srv.set(T(406, "Not Acceptable"))
    e = _err(srv)
    assert e.body == {}
    assert e.status_code == 406
    assert not isinstance(e, exc.TaskclusterAuthFailure)


def test_s6_body_parsed_json(srv):
    srv.set(J(404, json.dumps({"message": "nf", "code": "X"})))
    e = _err(srv)
    assert e.body == {"message": "nf", "code": "X"}
    assert e.status_code == 404


def test_s6_body_parsed_non_object_json(srv):
    srv.set(J(400, "[1, 2]"))
    e = _err(srv)
    assert e.body == [1, 2]


def test_s6_401_status_code(srv):
    srv.set(T(401, "nope"))
    e = _err(srv, exc.TaskclusterAuthFailure)
    assert e.status_code == 401


def test_s6_4xx_not_retried(srv):
    srv.set(T(404, "x"))
    _err(srv, retries=3)
    assert srv.count == 1


def test_s6_5xx_retried_then_success(srv):
    srv.set(T(503, "busy"), J(200, json.dumps({"ok": True})))
    assert srv.client(2).ping() == {"ok": True}
    assert srv.count == 2


def test_s6_success_results(srv):
    srv.set(J(200, json.dumps({"a": [1, 2]})), (204, TEXT_CT, b""))
    client = srv.client(0)
    assert client.ping() == {"a": [1, 2]}
    assert client.ping() is None
