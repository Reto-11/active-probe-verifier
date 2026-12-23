import http.server
import json
import threading

import pytest

import taskcluster.exceptions as exc
from taskcluster.client import createApiClient

MESSAGE = "Invalid task definition: missing provisionerId"


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        raw = json.dumps({"title": "Bad Request", "status": 400, "message": MESSAGE}).encode("utf-8")
        self.send_response(400)
        self.send_header("Content-Type", "application/problem+json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *args):
        pass


def test_s1_problem_json_message_is_used(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "*")
    monkeypatch.setenv("no_proxy", "*")
    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    thread.start()
    try:
        Client = createApiClient(
            "Fake",
            {"reference": {"serviceName": "fake", "apiVersion": "v1", "entries": [
                {"type": "function", "name": "ping", "method": "get", "route": "/ping", "args": []}
            ]}},
        )
        client = Client({"rootUrl": f"http://127.0.0.1:{server.server_address[1]}", "maxRetries": 0})
        with pytest.raises(exc.TaskclusterRestFailure) as err:
            client.ping()
        assert err.value.status_code == 400
        assert str(err.value) == MESSAGE
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
