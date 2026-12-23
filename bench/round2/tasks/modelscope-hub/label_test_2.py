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

def test_s1_dropped_endpoint_then_lookup_again(server):
    api = HubApi(endpoint=server.url)
    set_modes(server, internal="drop")
    assert HEADER not in headers(api)
    before = hits(server)
    set_modes(server)
    assert headers(api)[HEADER] == "cn-hangzhou"
    assert hits(server) > before


def test_s1_refused_connection_then_lookup_again(make_server):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    api = HubApi(endpoint="http://127.0.0.1:%d" % port)
    assert HEADER not in headers(api)
    server = make_server(port)
    server.region = "cn-beijing"
    assert headers(api)[HEADER] == "cn-beijing"
    assert hits(server) >= 1


@pytest.mark.parametrize("status", [500, 503])
def test_s1_endpoint_5xx_then_lookup_again(server, status):
    api = HubApi(endpoint=server.url)
    set_modes(server, internal=status)
    assert HEADER not in headers(api)
    set_modes(server)
    assert headers(api)[HEADER] == "cn-hangzhou"


def test_s1_region_step_dropped_then_lookup_again(server):
    api = HubApi(endpoint=server.url)
    set_modes(server, region="drop")
    assert HEADER not in headers(api)
    before = hits(server)
    set_modes(server)
    assert headers(api)[HEADER] == "cn-hangzhou"
    # the whole lookup is done again, starting with the first step
    assert hits(server) > before


@pytest.mark.parametrize("status", [500, 502])
def test_s1_region_step_5xx_then_lookup_again(server, status):
    api = HubApi(endpoint=server.url)
    set_modes(server, region=status)
    assert HEADER not in headers(api)
    before = hits(server)
    set_modes(server)
    assert headers(api)[HEADER] == "cn-hangzhou"
    assert hits(server) > before


def test_s1_second_need_repeats_failed_lookup(server):
    api = HubApi(endpoint=server.url)
    set_modes(server, internal="drop")
    assert HEADER not in headers(api)
    first = hits(server)
    assert first >= 1
    assert HEADER not in headers(api)
    assert hits(server) > first


# ---------------------------------------------------------------- S2

def test_s2_two_failed_lookups_stop_lookups(server):
    api = HubApi(endpoint=server.url)
    set_modes(server, internal="drop")
    headers(api)
    headers(api)
    set_modes(server)
    before_i, before_r = hits(server), hits(server, "region")
    for _ in range(3):
        assert HEADER not in headers(api)
    assert hits(server) == before_i
    assert hits(server, "region") == before_r


@pytest.mark.parametrize(
    "first,second",
    [
        (("drop", "ok"), ("ok", 500)),
        (("ok", "drop"), (503, "ok")),
        ((500, "ok"), (500, "ok")),
        (("ok", 502), ("ok", "drop")),
    ],
)
def test_s2_mixed_failing_steps_count(server, first, second):
    api = HubApi(endpoint=server.url)
    set_modes(server, *first)
    assert HEADER not in headers(api)
    set_modes(server, *second)
    assert HEADER not in headers(api)
    set_modes(server)
    before_i, before_r = hits(server), hits(server, "region")
    assert HEADER not in headers(api)
    assert HEADER not in headers(api)
    assert hits(server) == before_i
    assert hits(server, "region") == before_r


# ---------------------------------------------------------------- S3

@pytest.mark.parametrize(
    "delays",
    [{"internal": 0.45}, {"region": 0.45}, {"internal": 0.45, "region": 0.45}],
)
def test_s3_slow_steps_succeed_first_time(server, delays):
    server.delays = dict(delays)
    api = HubApi(endpoint=server.url)
    assert headers(api)[HEADER] == "cn-hangzhou"
    before = hits(server)
    server.delays = {}
    assert headers(api)[HEADER] == "cn-hangzhou"
    assert hits(server) == before


# ---------------------------------------------------------------- S4

def test_s4_hanging_endpoint_is_bounded(server):
    api = HubApi(endpoint=server.url)
    set_modes(server, internal="hang")
    start = time.monotonic()
    result = headers(api)
    elapsed = time.monotonic() - start
    assert HEADER not in result
    assert elapsed <= 5.75
    set_modes(server)
    assert headers(api)[HEADER] == "cn-hangzhou"


def test_s4_hanging_region_step_is_bounded(server):
    api = HubApi(endpoint=server.url)
    set_modes(server, region="hang")
    start = time.monotonic()
    result = headers(api)
    elapsed = time.monotonic() - start
    assert HEADER not in result
    assert elapsed <= 5.75
    set_modes(server)
    assert headers(api)[HEADER] == "cn-hangzhou"


# ---------------------------------------------------------------- S5

def test_s5_successful_lookup_is_final(server):
    api = HubApi(endpoint=server.url)
    assert headers(api)[HEADER] == "cn-hangzhou"
    before_i, before_r = hits(server), hits(server, "region")
    set_modes(server, internal="drop", region="drop")
    for _ in range(4):
        assert headers(api)[HEADER] == "cn-hangzhou"
    assert hits(server) == before_i
    assert hits(server, "region") == before_r


def test_s5_no_query_address_is_final(server):
    api = HubApi(endpoint=server.url)
    set_modes(server, internal="noaddr")
    assert HEADER not in headers(api)
    before = hits(server)
    set_modes(server)
    for _ in range(3):
        assert HEADER not in headers(api)
    assert hits(server) == before
    assert hits(server, "region") == 0


def test_s5_success_after_failure_is_final(server):
    api = HubApi(endpoint=server.url)
    set_modes(server, region="drop")
    assert HEADER not in headers(api)
    set_modes(server)
    assert headers(api)[HEADER] == "cn-hangzhou"
    before = hits(server)
    set_modes(server, internal="drop")
    for _ in range(3):
        assert headers(api)[HEADER] == "cn-hangzhou"
    assert hits(server) == before


def test_s5_no_address_after_failure_is_final(server):
    api = HubApi(endpoint=server.url)
    set_modes(server, internal=500)
    assert HEADER not in headers(api)
    set_modes(server, internal="noaddr")
    assert HEADER not in headers(api)
    before = hits(server)
    set_modes(server)
    for _ in range(3):
        assert HEADER not in headers(api)
    assert hits(server) == before






def test_s5_concurrent_after_failure_single_lookup(server):
    api = HubApi(endpoint=server.url)
    set_modes(server, internal="drop")
    assert HEADER not in headers(api)
    set_modes(server)
    server.delays = {"internal": 0.3}
    before = hits(server)
    results = run_threads(api)
    assert all(r is not None and r.get(HEADER) == "cn-hangzhou" for r in results)
    assert hits(server) - before == 1


# ---------------------------------------------------------------- S6

def test_s6_explicit_region_without_lookup(server, env):
    env.setenv(constants.ENV_INTRA_CLOUD_REGION, "cn-shanghai")
    api = HubApi(endpoint=server.url)
    set_modes(server, internal="drop")
    for _ in range(3):
        assert headers(api)[HEADER] == "cn-shanghai"
    set_modes(server)
    assert headers(api)[HEADER] == "cn-shanghai"
    assert hits(server) == 0
    assert hits(server, "region") == 0


def test_s6_explicit_region_sent_after_failed_lookups(server, env):
    api = HubApi(endpoint=server.url)
    set_modes(server, internal="drop")
    headers(api)
    headers(api)
    env.setenv(constants.ENV_INTRA_CLOUD_REGION, "cn-shenzhen")
    assert headers(api)[HEADER] == "cn-shenzhen"


def test_s6_disabled_means_no_lookup_no_header(server, env):
    env.setenv(constants.ENV_INTRA_CLOUD_ACCELERATION, "false")
    api = HubApi(endpoint=server.url)
    for _ in range(3):
        assert HEADER not in headers(api)
    assert hits(server) == 0
    assert hits(server, "region") == 0


def test_s6_disabled_does_not_use_up_lookups(server, env):
    env.setenv(constants.ENV_INTRA_CLOUD_ACCELERATION, "false")
    api = HubApi(endpoint=server.url)
    set_modes(server, internal="drop")
    for _ in range(3):
        assert HEADER not in headers(api)
    assert hits(server) == 0
    env.delenv(constants.ENV_INTRA_CLOUD_ACCELERATION, raising=False)
    set_modes(server)
    assert headers(api)[HEADER] == "cn-hangzhou"


def test_s6_clients_independent_after_exhaustion(server):
    api1 = HubApi(endpoint=server.url)
    set_modes(server, internal="drop")
    headers(api1)
    headers(api1)
    set_modes(server)
    api2 = HubApi(endpoint=server.url)
    assert headers(api2)[HEADER] == "cn-hangzhou"
    assert HEADER not in headers(api1)


def test_s6_clients_independent_after_success(server):
    api1 = HubApi(endpoint=server.url)
    assert headers(api1)[HEADER] == "cn-hangzhou"
    before = hits(server)
    set_modes(server, internal="noaddr")
    api2 = HubApi(endpoint=server.url)
    assert HEADER not in headers(api2)
    assert hits(server) > before
    assert headers(api1)[HEADER] == "cn-hangzhou"


def test_s6_failure_on_one_client_does_not_affect_other(server):
    api1 = HubApi(endpoint=server.url)
    api2 = HubApi(endpoint=server.url)
    set_modes(server, internal="drop")
    assert HEADER not in headers(api1)
    set_modes(server)
    assert headers(api2)[HEADER] == "cn-hangzhou"
    assert headers(api1)[HEADER] == "cn-hangzhou"
