"""Behavioural tests: a failed intra-cloud region lookup must not be remembered as "no region"."""
import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from modelscope_hub import constants
from modelscope_hub.api import HubApi

HEADER = "x-aliyun-region-id"
INFO_PATH = "/api/v1/repos/internalAccelerationInfo"


@pytest.fixture
def server(monkeypatch, tmp_path):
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

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            srv = self.server
            kind = "region" if self.path.startswith("/region") else "info"
            with srv.lock:
                srv.hits[kind] += 1
                srv.paths.append(self.path)
            mode = srv.modes[kind]
            if isinstance(mode, tuple):
                time.sleep(mode[1])
                mode = "ok"
            try:
                if mode == "drop":
                    return
                if mode == "hang":
                    srv.release.wait(20)
                    return
                if mode.isdigit():
                    self.send_response(int(mode))
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if kind == "region":
                    body = srv.region_body.encode()
                else:
                    address = srv.region_addr or (srv.url + "/region")
                    if mode == "empty":
                        payload = {"Data": {"InternalRegionQueryAddress": ""}}
                    elif mode == "nodata":
                        payload = {"Data": {}}
                    elif mode == "nobody":
                        payload = {}
                    else:
                        payload = {"Data": {"InternalRegionQueryAddress": address}}
                    body = json.dumps(payload).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionError, OSError):
                pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    httpd.daemon_threads = True
    httpd.url = "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.lock = threading.Lock()
    httpd.hits = {"info": 0, "region": 0}
    httpd.paths = []
    httpd.modes = {"info": "ok", "region": "ok"}
    httpd.region_body = "cn-hangzhou"
    httpd.region_addr = None
    httpd.release = threading.Event()
    thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    thread.start()
    yield httpd
    httpd.release.set()
    httpd.shutdown()
    httpd.server_close()
    thread.join(5)


def headers(api, **kw):
    return api.downloader._build_download_headers(**kw)


def heal(server):
    server.modes["info"] = "ok"
    server.modes["region"] = "ok"
    server.region_addr = None


def fail(server, step, kind):
    heal(server)
    server.modes[step] = kind


def total_hits(server):
    return server.hits["info"] + server.hits["region"]


def dead_url():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return "http://127.0.0.1:%d" % port


# ---------------------------------------------------------------- basics

def test_healthy_lookup_sends_region(server):
    api = HubApi(endpoint=server.url)
    assert headers(api)[HEADER] == "cn-hangzhou"
    assert server.hits == {"info": 1, "region": 1}
    assert server.paths[0] == INFO_PATH
    assert server.paths[1].startswith("/region")


def test_region_body_is_stripped(server):
    server.region_body = "  cn-shanghai \n"
    api = HubApi(endpoint=server.url)
    assert headers(api)[HEADER] == "cn-shanghai"


def test_other_headers_present_without_region(server):
    server.modes["info"] = "drop"
    api = HubApi(endpoint=server.url)
    h1 = headers(api)
    assert HEADER not in h1
    assert h1["Accept-Encoding"] == "identity"
    assert h1["user-agent"]
    assert h1["snapshot-identifier"]
    heal(server)
    h2 = headers(api)
    assert h2[HEADER] == "cn-hangzhou"
    assert h2["snapshot-identifier"] != h1["snapshot-identifier"]


def test_success_is_final_and_cached(server):
    api = HubApi(endpoint=server.url)
    for _ in range(30):
        assert headers(api)[HEADER] == "cn-hangzhou"
    assert server.hits == {"info": 1, "region": 1}


# ---------------------------------------------------------------- failure then recovery

@pytest.mark.parametrize("kind", ["drop", "500", "502", "503", "504"])
def test_step1_failure_then_recovery(server, kind):
    api = HubApi(endpoint=server.url)
    fail(server, "info", kind)
    assert HEADER not in headers(api)
    heal(server)
    assert headers(api)[HEADER] == "cn-hangzhou"


@pytest.mark.parametrize("kind", ["drop", "500", "502", "503", "504"])
def test_step2_failure_then_recovery(server, kind):
    api = HubApi(endpoint=server.url)
    fail(server, "region", kind)
    assert HEADER not in headers(api)
    assert server.hits["info"] == 1
    heal(server)
    assert headers(api)[HEADER] == "cn-hangzhou"


def test_retry_repeats_whole_lookup(server):
    api = HubApi(endpoint=server.url)
    fail(server, "region", "drop")
    headers(api)
    assert server.hits == {"info": 1, "region": 1}
    heal(server)
    assert headers(api)[HEADER] == "cn-hangzhou"
    assert server.hits == {"info": 2, "region": 2}


def test_failed_step1_makes_no_second_step_request(server):
    api = HubApi(endpoint=server.url)
    fail(server, "info", "503")
    assert HEADER not in headers(api)
    assert server.hits == {"info": 1, "region": 0}


def test_connection_refused_on_step1_then_recovery(server):
    api = HubApi(endpoint=dead_url())
    assert HEADER not in headers(api)
    # a second client against a live server works; the dead one stays headerless or retries
    api2 = HubApi(endpoint=server.url)
    assert headers(api2)[HEADER] == "cn-hangzhou"


def test_connection_refused_on_step2_then_recovery(server):
    api = HubApi(endpoint=server.url)
    server.region_addr = dead_url() + "/region"
    assert HEADER not in headers(api)
    assert server.hits["info"] == 1
    server.region_addr = None
    assert headers(api)[HEADER] == "cn-hangzhou"
    assert server.hits["info"] == 2


def test_success_after_failure_is_final_even_if_server_goes_down(server):
    api = HubApi(endpoint=server.url)
    fail(server, "info", "drop")
    assert HEADER not in headers(api)
    heal(server)
    assert headers(api)[HEADER] == "cn-hangzhou"
    before = dict(server.hits)
    server.modes["info"] = "drop"
    for _ in range(10):
        assert headers(api)[HEADER] == "cn-hangzhou"
    assert server.hits == before


def test_success_after_failure_is_final_after_two_failure_budget_unused(server):
    api = HubApi(endpoint=server.url)
    fail(server, "region", "500")
    headers(api)
    heal(server)
    assert headers(api)[HEADER] == "cn-hangzhou"
    server.region_body = "cn-beijing"
    assert headers(api)[HEADER] == "cn-hangzhou"


# ---------------------------------------------------------------- two failures budget

@pytest.mark.parametrize("first", ["info", "region"])
@pytest.mark.parametrize("second", ["info", "region"])
@pytest.mark.parametrize("kind", ["drop", "503"])
def test_stops_after_two_failed_lookups(server, first, second, kind):
    api = HubApi(endpoint=server.url)
    fail(server, first, kind)
    assert HEADER not in headers(api)
    fail(server, second, kind)
    assert HEADER not in headers(api)
    heal(server)
    before = dict(server.hits)
    for _ in range(5):
        assert HEADER not in headers(api)
    assert server.hits == before


def test_two_failed_lookups_exactly_then_no_more(server):
    server.modes["info"] = "drop"
    api = HubApi(endpoint=server.url)
    for _ in range(40):
        assert HEADER not in headers(api)
    assert server.hits["info"] == 2
    assert server.hits["region"] == 0


def test_one_failure_does_not_exhaust_budget(server):
    api = HubApi(endpoint=server.url)
    fail(server, "info", "500")
    headers(api)
    heal(server)
    # third request still gets a lookup because only one failed
    assert headers(api)[HEADER] == "cn-hangzhou"


def test_mixed_failure_kinds_count_together(server):
    api = HubApi(endpoint=server.url)
    fail(server, "info", "drop")
    headers(api)
    server.region_addr = dead_url() + "/region"
    server.modes["info"] = "ok"
    headers(api)
    server.region_addr = None
    heal(server)
    before = dict(server.hits)
    assert HEADER not in headers(api)
    assert server.hits == before


# ---------------------------------------------------------------- no region answers are final

@pytest.mark.parametrize("mode", ["empty", "nodata", "nobody"])
def test_no_query_address_is_final(server, mode):
    server.modes["info"] = mode
    api = HubApi(endpoint=server.url)
    for _ in range(5):
        assert HEADER not in headers(api)
    assert server.hits == {"info": 1, "region": 0}
    heal(server)
    assert HEADER not in headers(api)
    assert server.hits == {"info": 1, "region": 0}


def test_no_query_address_after_failure_is_final(server):
    api = HubApi(endpoint=server.url)
    fail(server, "info", "drop")
    assert HEADER not in headers(api)
    server.modes["info"] = "empty"
    assert HEADER not in headers(api)
    assert server.hits["info"] == 2
    heal(server)
    for _ in range(5):
        assert HEADER not in headers(api)
    assert server.hits["info"] == 2
    assert server.hits["region"] == 0


# ---------------------------------------------------------------- timing

def test_slow_but_healthy_steps_succeed(server):
    server.modes["info"] = ("slow", 0.4)
    server.modes["region"] = ("slow", 0.4)
    api = HubApi(endpoint=server.url)
    t = time.monotonic()
    assert headers(api)[HEADER] == "cn-hangzhou"
    assert time.monotonic() - t < 5.0


def test_moderately_slow_step1_succeeds(server):
    server.modes["info"] = ("slow", 0.3)
    api = HubApi(endpoint=server.url)
    assert headers(api)[HEADER] == "cn-hangzhou"


def test_moderately_slow_step2_succeeds(server):
    server.modes["region"] = ("slow", 0.3)
    api = HubApi(endpoint=server.url)
    assert headers(api)[HEADER] == "cn-hangzhou"


def test_hanging_step1_is_bounded_and_retried(server):
    server.modes["info"] = "hang"
    api = HubApi(endpoint=server.url)
    t = time.monotonic()
    assert HEADER not in headers(api)
    assert time.monotonic() - t <= 5.5
    server.release.set()
    heal(server)
    assert headers(api)[HEADER] == "cn-hangzhou"


def test_hanging_step2_is_bounded(server):
    server.modes["region"] = "hang"
    api = HubApi(endpoint=server.url)
    t = time.monotonic()
    assert HEADER not in headers(api)
    assert time.monotonic() - t <= 5.5
    server.release.set()
    heal(server)
    assert headers(api)[HEADER] == "cn-hangzhou"


# ---------------------------------------------------------------- concurrency

def _run_threads(api, n=8):
    barrier = threading.Barrier(n)
    results = [None] * n

    def work(i):
        barrier.wait()
        results[i] = headers(api)

    ts = [threading.Thread(target=work, args=(i,)) for i in range(n)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(20)
    return results


def test_concurrent_threads_single_lookup(server):
    server.modes["info"] = ("slow", 0.2)
    api = HubApi(endpoint=server.url)
    results = _run_threads(api)
    assert all(r and r[HEADER] == "cn-hangzhou" for r in results)
    assert server.hits == {"info": 1, "region": 1}


def test_concurrent_threads_after_failure_single_successful_lookup(server):
    api = HubApi(endpoint=server.url)
    fail(server, "info", "drop")
    assert HEADER not in headers(api)
    heal(server)
    server.modes["info"] = ("slow", 0.2)
    results = _run_threads(api)
    assert all(r and r[HEADER] == "cn-hangzhou" for r in results)
    assert server.hits["info"] == 2
    assert server.hits["region"] == 1


def test_concurrent_threads_no_region_single_lookup(server):
    server.modes["info"] = "empty"
    api = HubApi(endpoint=server.url)
    results = _run_threads(api)
    assert all(r is not None and HEADER not in r for r in results)
    assert server.hits["info"] == 1


def test_concurrent_threads_failures_bounded(server):
    server.modes["info"] = "drop"
    api = HubApi(endpoint=server.url)
    results = _run_threads(api)
    assert all(r is not None and HEADER not in r for r in results)
    assert server.hits["info"] <= 2
    heal(server)
    before = dict(server.hits)
    assert HEADER not in headers(api)
    assert server.hits == before


# ---------------------------------------------------------------- unchanged behaviour

def test_explicit_region_no_lookup(server, monkeypatch):
    monkeypatch.setenv(constants.ENV_INTRA_CLOUD_REGION, "cn-beijing")
    api = HubApi(endpoint=server.url)
    for _ in range(3):
        assert headers(api)[HEADER] == "cn-beijing"
    assert total_hits(server) == 0


def test_explicit_region_with_broken_endpoint(server, monkeypatch):
    monkeypatch.setenv(constants.ENV_INTRA_CLOUD_REGION, "cn-beijing")
    server.modes["info"] = "drop"
    api = HubApi(endpoint=server.url)
    assert headers(api)[HEADER] == "cn-beijing"
    assert total_hits(server) == 0


@pytest.mark.parametrize("value", ["false", "0", "False"])
def test_acceleration_off_no_lookup_no_header(server, monkeypatch, value):
    monkeypatch.setenv(constants.ENV_INTRA_CLOUD_ACCELERATION, value)
    api = HubApi(endpoint=server.url)
    for _ in range(3):
        assert HEADER not in headers(api)
    assert total_hits(server) == 0


def test_acceleration_off_with_explicit_region_no_header(server, monkeypatch):
    monkeypatch.setenv(constants.ENV_INTRA_CLOUD_ACCELERATION, "false")
    monkeypatch.setenv(constants.ENV_INTRA_CLOUD_REGION, "cn-beijing")
    api = HubApi(endpoint=server.url)
    assert HEADER not in headers(api)
    assert total_hits(server) == 0


def test_accelerate_false_argument_no_lookup(server):
    api = HubApi(endpoint=server.url)
    assert HEADER not in headers(api, accelerate=False)
    assert total_hits(server) == 0
    assert headers(api)[HEADER] == "cn-hangzhou"


def test_clients_keep_separate_state_success(server):
    a = HubApi(endpoint=server.url)
    b = HubApi(endpoint=server.url)
    assert headers(a)[HEADER] == "cn-hangzhou"
    assert headers(b)[HEADER] == "cn-hangzhou"
    assert server.hits == {"info": 2, "region": 2}


def test_clients_keep_separate_state_failure_budget(server):
    a = HubApi(endpoint=server.url)
    b = HubApi(endpoint=server.url)
    server.modes["info"] = "drop"
    headers(a)
    headers(a)
    assert server.hits["info"] == 2
    headers(a)
    assert server.hits["info"] == 2
    heal(server)
    assert headers(b)[HEADER] == "cn-hangzhou"
    assert HEADER not in headers(a)


def test_clients_keep_separate_state_no_region(server):
    a = HubApi(endpoint=server.url)
    b = HubApi(endpoint=server.url)
    server.modes["info"] = "empty"
    assert HEADER not in headers(a)
    heal(server)
    assert headers(b)[HEADER] == "cn-hangzhou"
    assert HEADER not in headers(a)
