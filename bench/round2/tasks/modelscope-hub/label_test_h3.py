import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from modelscope_hub import constants
from modelscope_hub.api import HubApi

HEADER = "x-aliyun-region-id"


def test_s2_timed_out_lookups_count_toward_limit(monkeypatch, tmp_path):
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

    release = threading.Event()
    state = {"hang": True, "hits": 0}
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            with lock:
                state["hits"] += 1
                hang = state["hang"]
            if hang:
                release.wait(15)  # never answers
                return
            if self.path.startswith("/region"):
                body = b"cn-hangzhou"
            else:
                body = json.dumps({"Data": {"InternalRegionQueryAddress": self.server.url + "/region"}}).encode()
            try:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except OSError:
                pass

    class QuietServer(ThreadingHTTPServer):
        daemon_threads = True

        def handle_error(self, request, client_address):
            pass

    httpd = QuietServer(("127.0.0.1", 0), Handler)
    httpd.url = "http://127.0.0.1:%d" % httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    thread.start()
    try:
        api = HubApi(endpoint=httpd.url)
        assert HEADER not in api.downloader._build_download_headers()
        assert HEADER not in api.downloader._build_download_headers()
        with lock:
            state["hang"] = False
            before = state["hits"]
        for _ in range(3):
            assert HEADER not in api.downloader._build_download_headers()
        with lock:
            assert state["hits"] == before
    finally:
        release.set()
        httpd.shutdown()
        httpd.server_close()
        thread.join(5)
