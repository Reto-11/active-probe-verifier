import http.server
import threading

from taskcluster.client import createApiClient


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"hello there"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def test_s6_non_json_success_result_unchanged(monkeypatch):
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
        result = client.ping()
        assert isinstance(result, dict)
        assert "response" in result
        assert result["response"].status_code == 200
        assert result["response"].text == "hello there"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
