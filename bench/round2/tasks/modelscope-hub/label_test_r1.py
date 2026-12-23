"""Independent label suite: region lookup failures, retry budget, timeouts, finality, isolation."""
import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from modelscope_hub import constants
from modelscope_hub.api import HubApi

HEADER = "x-aliyun-region-id"
INTERNAL = "/api/v1/repos/internalAccelerationInfo"


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, *args):
        pass

    def _send(self, status, body):
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        srv = self.server
        if self.path.startswith("/region"):
            step = "region"
        elif self.path.startswith(INTERNAL):
            step = "internal"
        else:
            step = "other"
        with srv.lock:
            srv.hits[step] = srv.hits.get(step, 0) + 1
        if step == "other":
            self._send(404, b"")
            return
        mode = srv.modes[step]
        if mode == "drop":
            return  # close the connection without answering
        if mode == "hang":
            srv.release.wait(15)
            return
        if isinstance(mode, int):
            self._send(mode, b"error")
            return
        delay = srv.delays.get(step, 0)
        if delay:
            time.sleep(delay)
        if step == "region":
            body = srv.region.encode()
        elif mode == "noaddr":
            body = json.dumps({"Data": {"InternalRegionQueryAddress": ""}}).encode()
        else:
            body = json.dumps({"Data": {"InternalRegionQueryAddress": srv.url + "/region"}}).encode()
        self._send(200, body)


def _start(port=0):
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    httpd.daemon_threads = True
    httpd.url = "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.lock = threading.Lock()
    httpd.hits = {}
    httpd.modes = {"internal": "ok", "region": "ok"}
    httpd.delays = {}
    httpd.region = "cn-hangzhou"
    httpd.release = threading.Event()
    httpd.thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    httpd.thread.start()
    return httpd


@pytest.fixture
def env(monkeypatch, tmp_path):
    for name in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy", "HTTPS_PROXY", "https_proxy"):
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
    return monkeypatch


@pytest.fixture
def make_server(env):
    servers = []

    def make(port=0):
        s = _start(port)
        servers.append(s)
        return s

    yield make
    for s in servers:
        s.release.set()
        s.shutdown()
        s.server_close()
        s.thread.join(5)


@pytest.fixture
def server(make_server):
    return make_server()


def headers(api):
    return api.downloader._build_download_headers()


def hits(server, step="internal"):
    with server.lock:
        return server.hits.get(step, 0)


def set_modes(server, internal="ok", region="ok"):
    server.modes = {"internal": internal, "region": region}


def run_threads(api, n=8):
    barrier = threading.Barrier(n)
    results = [None] * n
    errors = []

    def work(i):
        try:
            barrier.wait(10)
            results[i] = headers(api)
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    threads = [threading.Thread(target=work, args=(i,), daemon=True) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(20)
    assert not errors
    return results


# ---------------------------------------------------------------- S1













# ---------------------------------------------------------------- S2





# ---------------------------------------------------------------- S3



# ---------------------------------------------------------------- S4





# ---------------------------------------------------------------- S5









def test_s5_concurrent_success_single_lookup(server):
    server.delays = {"internal": 0.3}
    api = HubApi(endpoint=server.url)
    results = run_threads(api)
    assert all(r is not None and r.get(HEADER) == "cn-hangzhou" for r in results)
    assert hits(server) == 1
    assert hits(server, "region") == 1
    assert headers(api)[HEADER] == "cn-hangzhou"
    assert hits(server) == 1


def test_s5_concurrent_no_address_single_lookup(server):
    server.delays = {"internal": 0.3}
    set_modes(server, internal="noaddr")
    api = HubApi(endpoint=server.url)
    results = run_threads(api)
    assert all(r is not None and HEADER not in r for r in results)
    assert hits(server) == 1
    set_modes(server)
    assert HEADER not in headers(api)
    assert hits(server) == 1




# ---------------------------------------------------------------- S6
