"""A failed region lookup must not switch acceleration off for good."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from modelscope_hub import constants
from modelscope_hub.api import HubApi


@pytest.fixture
def server(monkeypatch, tmp_path):
    for name in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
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

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.server.down:
                return  # close the connection without answering
            if self.path.startswith("/region"):
                body = b"cn-hangzhou"
            else:
                address = self.server.url + "/region"
                body = json.dumps({"Data": {"InternalRegionQueryAddress": address}}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    httpd.daemon_threads = True
    httpd.url = "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.down = False
    thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    thread.start()
    yield httpd
    httpd.shutdown()
    httpd.server_close()
    thread.join(5)


def test_region_is_looked_up_again_after_unreachable_endpoint(server):
    api = HubApi(endpoint=server.url)
    server.down = True
    assert "x-aliyun-region-id" not in api.downloader._build_download_headers()
    server.down = False
    assert api.downloader._build_download_headers()["x-aliyun-region-id"] == "cn-hangzhou"
