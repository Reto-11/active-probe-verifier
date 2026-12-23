import http.server
import threading

import pytest

import taskcluster.exceptions as exc
from taskcluster.client import createApiClient


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"Not Acceptable"
        self.send_response(406)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def root_url(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "*")
    monkeypatch.setenv("no_proxy", "*")
    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
    )
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()
    thread.join()


def test_plain_text_error_is_reported(root_url):
    Client = createApiClient(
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
    client = Client({"rootUrl": root_url, "maxRetries": 0})
    with pytest.raises(exc.TaskclusterRestFailure) as err:
        client.ping()
    assert str(err.value) == "Unknown Server Error 406\nNot Acceptable"
