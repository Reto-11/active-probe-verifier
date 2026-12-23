import http.server
import json
import threading

import pytest

import taskcluster.exceptions as exc
from taskcluster.client import createApiClient


REFERENCE = {
    "reference": {
        "serviceName": "fake",
        "apiVersion": "v1",
        "entries": [
            {
                "type": "function",
                "name": "ping",
                "method": "get",
                "route": "/ping",
                "args": [],
            }
        ],
    }
}


class Server:
    def __init__(self):
        self.responses = []
        self.count = 0
        self.lock = threading.Lock()

    def set(self, status, body=b"", ctype="text/plain; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.responses = [(status, body, ctype)]
        self.count = 0

    def set_sequence(self, seq):
        self.responses = [
            (s, b.encode("utf-8") if isinstance(b, str) else b, c) for s, b, c in seq
        ]
        self.count = 0


@pytest.fixture
def srv(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "*")
    monkeypatch.setenv("no_proxy", "*")
    monkeypatch.setattr("time.sleep", lambda s: None)
    state = Server()

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            with state.lock:
                idx = min(state.count, len(state.responses) - 1)
                state.count += 1
                status, body, ctype = state.responses[idx]
            self.send_response(status)
            if ctype:
                self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if status != 204:
                self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
    )
    thread.start()
    state.root_url = f"http://127.0.0.1:{server.server_address[1]}"
    yield state
    server.shutdown()
    server.server_close()
    thread.join()


def make_client(srv, retries=0):
    Client = createApiClient("Fake", REFERENCE)
    return Client({"rootUrl": srv.root_url, "maxRetries": retries})


def call_error(srv, retries=0):
    client = make_client(srv, retries)
    with pytest.raises(exc.TaskclusterRestFailure) as err:
        client.ping()
    return err.value


# ---- reported case ----


def test_reported_case(srv):
    srv.set(406, "Not Acceptable")
    e = call_error(srv)
    assert str(e) == "Unknown Server Error 406\nNot Acceptable"
    assert e.status_code == 406
    assert e.body == {}
    assert type(e) is exc.TaskclusterRestFailure


@pytest.mark.parametrize(
    "status",
    [400, 402, 403, 404, 405, 406, 409, 410, 418, 422, 429, 451, 499],
)
def test_plain_text_4xx(srv, status):
    srv.set(status, "some plain text")
    e = call_error(srv)
    assert str(e) == f"Unknown Server Error {status}\nsome plain text"
    assert e.status_code == status
    assert e.body == {}


@pytest.mark.parametrize("status", [501, 502, 503, 504, 507, 599])
def test_plain_text_5xx_other(srv, status):
    srv.set(status, "gateway says no")
    e = call_error(srv)
    assert str(e) == f"Unknown Server Error {status}\ngateway says no"
    assert e.status_code == status


def test_html_body(srv):
    html = "<html><body><h1>502 Bad Gateway</h1></body></html>"
    srv.set(502, html, "text/html")
    e = call_error(srv)
    assert str(e) == "Unknown Server Error 502\n" + html


def test_no_content_type(srv):
    srv.set(406, "Not Acceptable", None)
    e = call_error(srv)
    assert str(e) == "Unknown Server Error 406\nNot Acceptable"


# ---- message present ----


@pytest.mark.parametrize("status", [400, 401, 403, 404, 406, 429, 500, 502])
def test_message_used_whatever_status(srv, status):
    srv.set(status, json.dumps({"message": "custom msg", "code": "X"}), "application/json")
    e = call_error(srv)
    assert str(e) == "custom msg"
    assert e.status_code == status
    assert e.body == {"message": "custom msg", "code": "X"}


def test_message_long_not_truncated(srv):
    msg = "m" * 5000
    srv.set(404, json.dumps({"message": msg}), "application/json")
    e = call_error(srv)
    assert str(e) == msg


def test_message_multiline_unicode_unaltered(srv):
    msg = "line one\nline two — ünïcödé ✓\n  trailing  "
    srv.set(400, json.dumps({"message": msg}), "application/json")
    e = call_error(srv)
    assert str(e) == msg


def test_message_with_wrong_content_type(srv):
    srv.set(409, json.dumps({"message": "hello"}), "text/plain")
    e = call_error(srv)
    assert str(e) == "hello"
    assert e.body == {"message": "hello"}


def test_message_401_is_auth_failure_with_message(srv):
    srv.set(401, json.dumps({"message": "bad creds"}), "application/json")
    client = make_client(srv)
    with pytest.raises(exc.TaskclusterAuthFailure) as err:
        client.ping()
    assert str(err.value) == "bad creds"
    assert err.value.status_code == 401


# ---- 401 / 500 special ----


def test_401_plain_text(srv):
    srv.set(401, "Unauthorized")
    client = make_client(srv)
    with pytest.raises(exc.TaskclusterAuthFailure) as err:
        client.ping()
    assert str(err.value) == "Authentication Error"
    assert err.value.status_code == 401
    assert err.value.body == {}


def test_401_empty_body(srv):
    srv.set(401, b"")
    client = make_client(srv)
    with pytest.raises(exc.TaskclusterAuthFailure) as err:
        client.ping()
    assert str(err.value) == "Authentication Error"


def test_500_plain_text(srv):
    srv.set(500, "oops")
    e = call_error(srv)
    assert str(e) == "Internal Server Error"
    assert e.status_code == 500
    assert e.body == {}
    assert not isinstance(e, exc.TaskclusterAuthFailure)


def test_500_empty_body(srv):
    srv.set(500, b"")
    e = call_error(srv)
    assert str(e) == "Internal Server Error"


@pytest.mark.parametrize(
    "body",
    ['{"error": "x"}', "[1, 2, 3]", '"just a string"', "42", "null", "true", "{}"],
)
@pytest.mark.parametrize(
    "status,expected",
    [(401, "Authentication Error"), (500, "Internal Server Error")],
)
def test_special_statuses_with_json_no_message(srv, body, status, expected):
    srv.set(status, body, "application/json")
    client = make_client(srv)
    with pytest.raises(exc.TaskclusterRestFailure) as err:
        client.ping()
    assert str(err.value) == expected
    assert err.value.status_code == status


# ---- JSON bodies without message, other statuses ----


def test_json_object_without_message_uses_raw_text(srv):
    raw = '{"error":   "nope",\n  "code": 7}'
    srv.set(404, raw, "application/json")
    e = call_error(srv)
    assert str(e) == "Unknown Server Error 404\n" + raw
    assert e.body == {"error": "nope", "code": 7}


@pytest.mark.parametrize(
    "raw,parsed",
    [
        ("[1,   2,3]", [1, 2, 3]),
        ('"a string"', "a string"),
        ("42", 42),
        ("null", None),
        ("true", True),
        ("3.50", 3.5),
        ("[]", []),
    ],
)
def test_json_non_object_uses_raw_text(srv, raw, parsed):
    srv.set(404, raw, "application/json")
    e = call_error(srv)
    assert str(e) == "Unknown Server Error 404\n" + raw
    assert e.status_code == 404


def test_nested_message_not_top_level(srv):
    raw = '{"error": {"message": "deep"}}'
    srv.set(400, raw, "application/json")
    e = call_error(srv)
    assert str(e) == "Unknown Server Error 400\n" + raw


def test_invalid_json_with_message_text(srv):
    raw = '{"message": "oops"'
    srv.set(400, raw, "application/json")
    e = call_error(srv)
    assert str(e) == "Unknown Server Error 400\n" + raw
    assert e.body == {}


def test_empty_object_body(srv):
    srv.set(403, "{}", "application/json")
    e = call_error(srv)
    assert str(e) == "Unknown Server Error 403\n{}"
    assert e.body == {}


# ---- empty body ----


@pytest.mark.parametrize("status", [400, 404, 406, 502, 503])
def test_empty_body_other_status(srv, status):
    srv.set(status, b"")
    e = call_error(srv)
    assert str(e) == f"Unknown Server Error {status}\n"
    assert e.body == {}


# ---- truncation and exactness ----


@pytest.mark.parametrize("n", [1, 1023, 1024, 1025, 3000])
def test_truncation_lengths(srv, n):
    text = ("abcdefghij" * 400)[:n]
    srv.set(404, text)
    e = call_error(srv)
    assert str(e) == "Unknown Server Error 404\n" + text[:1024]


def test_truncation_limits_json_without_message(srv):
    raw = json.dumps({"k": "v" * 3000})
    srv.set(404, raw, "application/json")
    e = call_error(srv)
    assert str(e) == "Unknown Server Error 404\n" + raw[:1024]
    assert e.body == {"k": "v" * 3000}


def test_truncation_counts_characters_not_bytes(srv):
    text = "é" * 2000
    srv.set(418, text.encode("utf-8"), "text/plain; charset=utf-8")
    e = call_error(srv)
    assert str(e) == "Unknown Server Error 418\n" + "é" * 1024


def test_whitespace_and_newlines_preserved(srv):
    srv.set(406, "Not Acceptable\n")
    e = call_error(srv)
    assert str(e) == "Unknown Server Error 406\nNot Acceptable\n"


def test_multiline_body_preserved(srv):
    srv.set(400, "a\nb\r\nc  ")
    e = call_error(srv)
    assert str(e) == "Unknown Server Error 400\na\nb\r\nc  "


# ---- retries ----


def test_5xx_retried_then_success(srv):
    srv.set_sequence(
        [
            (500, "err", "text/plain"),
            (503, "err", "text/plain"),
            (200, json.dumps({"ok": 1}), "application/json"),
        ]
    )
    client = make_client(srv, retries=3)
    assert client.ping() == {"ok": 1}
    assert srv.count == 3


def test_5xx_retried_up_to_max_and_last_raised(srv):
    srv.set_sequence(
        [
            (500, json.dumps({"message": "first"}), "application/json"),
            (502, "second body", "text/plain"),
            (503, json.dumps({"message": "last"}), "application/json"),
        ]
    )
    e = call_error(srv, retries=2)
    assert srv.count == 3
    assert str(e) == "last"
    assert e.status_code == 503


def test_last_retry_text_message_formatted(srv):
    srv.set_sequence(
        [
            (500, "x", "text/plain"),
            (502, "bad gateway", "text/plain"),
        ]
    )
    e = call_error(srv, retries=1)
    assert srv.count == 2
    assert str(e) == "Unknown Server Error 502\nbad gateway"


def test_last_retry_500_is_internal_error(srv):
    srv.set(500, "boom")
    e = call_error(srv, retries=2)
    assert srv.count == 3
    assert str(e) == "Internal Server Error"


@pytest.mark.parametrize("status", [400, 401, 404, 406, 429])
def test_4xx_not_retried(srv, status):
    srv.set(status, "nope")
    client = make_client(srv, retries=3)
    with pytest.raises(exc.TaskclusterRestFailure):
        client.ping()
    assert srv.count == 1


# ---- unchanged behaviour ----


def test_success_json(srv):
    srv.set(200, json.dumps({"a": [1, 2]}), "application/json")
    assert make_client(srv).ping() == {"a": [1, 2]}


def test_success_204_returns_none(srv):
    srv.set(204, b"", None)
    assert make_client(srv).ping() is None


def test_success_non_json_returns_response_wrapper(srv):
    srv.set(200, "plain ok")
    result = make_client(srv).ping()
    assert set(result) == {"response"}
    assert result["response"].status_code == 200
    assert result["response"].text == "plain ok"


def test_exception_class_hierarchy(srv):
    srv.set(401, "x")
    client = make_client(srv)
    with pytest.raises(exc.TaskclusterFailure):
        client.ping()
    srv.set(404, "x")
    with pytest.raises(exc.TaskclusterRestFailure) as err:
        client.ping()
    assert not isinstance(err.value, exc.TaskclusterAuthFailure)


def test_body_is_parsed_json_for_message_errors(srv):
    payload = {"message": "m", "requestInfo": {"a": 1}, "list": [1, 2]}
    srv.set(404, json.dumps(payload), "application/json")
    e = call_error(srv)
    assert e.body == payload
