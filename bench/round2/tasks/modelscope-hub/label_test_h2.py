import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from modelscope_hub import constants
from modelscope_hub.api import HubApi

HEADER = "x-aliyun-region-id"


def test_s2_refused_lookups_count_toward_limit(monkeypatch, tmp_path):
    for name in ("HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("MODELSCOPE_CACHE", str(tmp_path / "cache"))
    for name in (
        constants.ENV_INTRA_CLOUD_ACCELERATION,
        constants.ENV_INTRA_CLOUD_REGION,
        "INTRA_CLOUD_ACCELERATION",
        "INTRA_CLOUD_ACCELERATION_REGION",
    ):
        monkeypatch.delenv(name, raising=False)

    holder = socket.socket()
    holder.bind(("127.0.0.1", 0))  # bound but not listening: connections are refused
    port = holder.getsockname()[1]
    try:
        api = HubApi(endpoint="http://127.0.0.1:%d" % port)
        assert HEADER not in api.downloader._build_download_headers()
        assert HEADER not in api.downloader._build_download_headers()
    finally:
        holder.close()

    hits = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            hits.append(self.path)
            if self.path.startswith("/region"):
                body = b"cn-hangzhou"
            else:
                address = "http://127.0.0.1:%d/region" % port
                body = json.dumps({"Data": {"InternalRegionQueryAddress": address}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    httpd.daemon_threads = True
    thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    thread.start()
    try:
        for _ in range(3):
            assert HEADER not in api.downloader._build_download_headers()
        assert hits == []
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(5)
