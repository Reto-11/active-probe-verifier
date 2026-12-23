import http.server
import json
import threading

import pytest

import taskcluster.exceptions as exc
from taskcluster.client import createApiClient

TEXT = "text/plain; charset=utf-8"
HTML = "text/html; charset=utf-8"
JSON = "application/json; charset=utf-8"


def make_client_class():
    return createApiClient(
        "Fake",
        {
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
        },
    )


class FakeService:
    """Answers with the scripted responses in order, repeating the last one."""

    def __init__(self):
        self.responses = []
        self.hits = 0
        self.root_url = None

    def call(self, *responses, max_retries=0):
        self.responses = list(responses)
        self.hits = 0
        client = make_client_class()(
            {"rootUrl": self.root_url, "maxRetries": max_retries}
        )
        return client.ping()

    def fail(self, status, ctype, body, max_retries=0):
        expected = (
            exc.TaskclusterAuthFailure if status == 401 else exc.TaskclusterRestFailure
        )
        with pytest.raises(expected) as err:
            self.call((status, ctype, body), max_retries=max_retries)
        assert err.value.status_code == status
        return err.value


@pytest.fixture
def service(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "*")
    monkeypatch.setenv("no_proxy", "*")
    fake = FakeService()

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            index = min(fake.hits, len(fake.responses) - 1)
            fake.hits += 1
            status, ctype, body = fake.responses[index]
            raw = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
    )
    thread.start()
    fake.root_url = f"http://127.0.0.1:{server.server_address[1]}"
    yield fake
    server.shutdown()
    server.server_close()
    thread.join()


@pytest.mark.parametrize(
    "status, message",
    [
        (404, "no such thing"),
        (401, "bad credentials"),
        (500, "database is down"),
        (503, "try later"),
        (400, "line one\n" + "m" * 3000),
    ],
    ids=["404", "401", "500", "503", "long"],
)
def test_s1_server_message_is_used_unaltered(service, status, message):
    body = json.dumps({"code": "SomeCode", "message": message})
    assert str(service.fail(status, JSON, body)) == message


OTHER_BODIES = [
    pytest.param(TEXT, "absolutely not", id="text"),
    pytest.param(TEXT, "", id="empty"),
    pytest.param(JSON, "{}", id="empty-object"),
    pytest.param(JSON, '{"foo": "bar"}', id="object"),
    pytest.param(JSON, '["message"]', id="list"),
]


@pytest.mark.parametrize("ctype, body", OTHER_BODIES)
def test_s2_401_without_message(service, ctype, body):
    assert str(service.fail(401, ctype, body)) == "Authentication Error"


@pytest.mark.parametrize("ctype, body", OTHER_BODIES)
def test_s3_500_without_message(service, ctype, body):
    assert str(service.fail(500, ctype, body)) == "Internal Server Error"


@pytest.mark.parametrize(
    "status, ctype, body",
    [
        pytest.param(406, TEXT, "Not Acceptable", id="text"),
        pytest.param(403, HTML, "<html>\n<p>No</p>\n</html>\n", id="html"),
        pytest.param(400, JSON, '{"message": "cut o', id="invalid-json"),
        pytest.param(404, TEXT, "", id="empty"),
        pytest.param(404, JSON, "{}", id="empty-object"),
        pytest.param(406, JSON, '{"foo":"bar",   "n": 1.50}', id="object-as-sent"),
        pytest.param(409, JSON, '{"error": {"message": "inner"}}', id="nested"),
        pytest.param(422, JSON, '[{"message": "inner"}]', id="list"),
        pytest.param(400, JSON, '"message"', id="string"),
        pytest.param(400, JSON, "42", id="number"),
        pytest.param(404, JSON, "null", id="null"),
        pytest.param(503, HTML, "<h1>Unavailable</h1>", id="503-html"),
        pytest.param(502, JSON, '{"foo": "bar"}', id="502-object"),
    ],
)
def test_s4_other_status_reports_status_and_body(service, status, ctype, body):
    error = service.fail(status, ctype, body)
    assert str(error) == f"Unknown Server Error {status}\n{body}"


@pytest.mark.parametrize(
    "ctype, body",
    [
        pytest.param(TEXT, "a" * 1023 + "b", id="exactly-1024"),
        pytest.param(TEXT, "a" * 1023 + "bc", id="1025"),
        pytest.param(JSON, json.dumps({"detail": "y" * 3000}), id="long-object"),
        pytest.param(TEXT, "\u00e9" * 1500, id="multibyte"),
    ],
)
def test_s5_body_text_limited_to_1024_characters(service, ctype, body):
    error = service.fail(418, ctype, body)
    assert str(error) == "Unknown Server Error 418\n" + body[:1024]


@pytest.mark.parametrize(
    "ctype, body, parsed",
    [
        pytest.param(JSON, '{"foo": "bar"}', {"foo": "bar"}, id="object"),
        pytest.param(JSON, "[1, 2]", [1, 2], id="list"),
        pytest.param(TEXT, "not json", {}, id="text"),
    ],
)
def test_s6_body_attribute_unchanged(service, ctype, body, parsed):
    assert service.fail(404, ctype, body).body == parsed


def test_s6_5xx_is_retried_then_last_response_is_reported(service):
    error = service.fail(503, TEXT, "overloaded", max_retries=1)
    assert service.hits == 2
    assert str(error) == "Unknown Server Error 503\noverloaded"


def test_s6_retry_can_succeed(service):
    result = service.call(
        (503, TEXT, "overloaded"), (200, JSON, '{"ok": true}'), max_retries=1
    )
    assert result == {"ok": True}
    assert service.hits == 2


def test_s6_4xx_is_not_retried(service):
    service.fail(404, TEXT, "missing", max_retries=1)
    assert service.hits == 1


def test_s6_success_without_message_is_returned(service):
    assert service.call((200, JSON, '{"foo": "bar"}')) == {"foo": "bar"}
