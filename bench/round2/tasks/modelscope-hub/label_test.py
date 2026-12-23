"""Region lookup behaviour, observed as loopback traffic and download request headers.

The headers are read from the method that builds them for every download request,
so no assumption is made about how the lookup itself is implemented.
"""
import json
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from modelscope_hub import constants
from modelscope_hub.api import HubApi

REGION = "cn-hangzhou"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        fake = self.server.fake
        step = "region" if self.path.startswith("/region") else "info"
        with fake.lock:
            fake.hits[step] += 1
            mode = fake.mode[step]
            delay = fake.delay[step]
            payload = fake.payload
        if delay:
            time.sleep(delay)
        if mode == "drop":
            return
        if mode == "hang":
            fake.release.wait(15)
            return
        if mode == "503":
            self.reply(503, b"unavailable")
        elif step == "region":
            self.reply(200, REGION.encode())
        else:
            if payload is None:
                payload = {"Data": {"InternalRegionQueryAddress": fake.address}}
            self.reply(200, json.dumps(payload).encode())

    def reply(self, status, body):
        try:
            self.send_response(status)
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


class Fake:
    def __init__(self, port=0):
        self.lock = threading.Lock()
        self.release = threading.Event()
        self.hits = {"info": 0, "region": 0}
        self.mode = {"info": "ok", "region": "ok"}
        self.delay = {"info": 0, "region": 0}
        self.payload = None
        self.httpd = QuietServer(("127.0.0.1", port), Handler)
        self.httpd.fake = self
        self.url = "http://127.0.0.1:%d" % self.httpd.server_address[1]
        self.address = self.url + "/region"
        self.thread = threading.Thread(
            target=self.httpd.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
        )
        self.thread.start()

    def heal(self):
        with self.lock:
            self.mode = {"info": "ok", "region": "ok"}
            self.payload = None

    def snapshot(self):
        with self.lock:
            return dict(self.hits)

    def close(self):
        self.release.set()
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(5)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch, tmp_path):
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


@pytest.fixture
def fake():
    server = Fake()
    yield server
    server.close()


def sent_region(api):
    return api.downloader._build_download_headers().get("x-aliyun-region-id")


# s1: a failed lookup is repeated the next time the region is needed


@pytest.mark.parametrize("step", ["info", "region"])
@pytest.mark.parametrize("failure", ["drop", "hang", "503"])
def test_s1_failed_step_is_retried_on_next_use(fake, step, failure):
    api = HubApi(endpoint=fake.url)
    fake.mode[step] = failure
    assert sent_region(api) is None
    before = fake.snapshot()
    assert before[step] >= 1
    fake.heal()
    assert sent_region(api) == REGION
    after = fake.snapshot()
    assert after["info"] > before["info"]
    assert after["region"] > before["region"]


def test_s1_refused_endpoint_is_retried():
    holder = socket.socket()
    holder.bind(("127.0.0.1", 0))  # bound but not listening: connections are refused
    port = holder.getsockname()[1]
    try:
        api = HubApi(endpoint="http://127.0.0.1:%d" % port)
        assert sent_region(api) is None
    finally:
        holder.close()
    server = Fake(port)
    try:
        assert sent_region(api) == REGION
    finally:
        server.close()


def test_s1_refused_query_address_is_retried(fake):
    holder = socket.socket()
    holder.bind(("127.0.0.1", 0))
    try:
        good = fake.address
        fake.address = "http://127.0.0.1:%d/region" % holder.getsockname()[1]
        api = HubApi(endpoint=fake.url)
        assert sent_region(api) is None
        fake.address = good
        assert sent_region(api) == REGION
    finally:
        holder.close()


# s2: two failed lookups are the limit


@pytest.mark.parametrize(
    "failures",
    [
        [("info", "drop"), ("info", "drop")],
        [("info", "503"), ("info", "503")],
        [("region", "drop"), ("region", "drop")],
        [("region", "503"), ("region", "503")],
        [("info", "drop"), ("region", "drop")],
        [("region", "503"), ("info", "drop")],
    ],
    ids=[
        "info-drop",
        "info-503",
        "region-drop",
        "region-503",
        "info-then-region",
        "region-then-info",
    ],
)
def test_s2_no_lookup_after_two_failures(fake, failures):
    api = HubApi(endpoint=fake.url)
    seen = fake.snapshot()
    for step, failure in failures:
        fake.heal()
        fake.mode[step] = failure
        assert sent_region(api) is None
        now = fake.snapshot()
        assert now["info"] > seen["info"]
        seen = now
    fake.heal()
    for _ in range(3):
        assert sent_region(api) is None
    assert fake.snapshot() == seen


# s3: slow but healthy steps


@pytest.mark.parametrize("slow", [("info",), ("region",), ("info", "region")], ids="-".join)
def test_s3_slow_steps_succeed_first_time(fake, slow):
    for step in slow:
        fake.delay[step] = 0.4
    api = HubApi(endpoint=fake.url)
    assert sent_region(api) == REGION


# s4: a silent step does not hold up the lookup


@pytest.mark.parametrize("step", ["info", "region"])
def test_s4_silent_step_is_bounded(fake, step):
    fake.mode[step] = "hang"
    api = HubApi(endpoint=fake.url)
    start = time.monotonic()
    assert sent_region(api) is None
    assert time.monotonic() - start < 5


# s5: a completed lookup is final


def test_s5_found_region_is_kept(fake):
    api = HubApi(endpoint=fake.url)
    assert sent_region(api) == REGION
    before = fake.snapshot()
    fake.mode["info"] = "drop"
    for _ in range(4):
        assert sent_region(api) == REGION
    assert fake.snapshot() == before


@pytest.mark.parametrize("step", ["info", "region"])
def test_s5_region_found_after_failure_is_kept(fake, step):
    api = HubApi(endpoint=fake.url)
    fake.mode[step] = "drop"
    assert sent_region(api) is None
    fake.heal()
    assert sent_region(api) == REGION
    before = fake.snapshot()
    fake.mode[step] = "drop"
    for _ in range(3):
        assert sent_region(api) == REGION
    assert fake.snapshot() == before


@pytest.mark.parametrize(
    "payload",
    [{"Code": 200}, {"Data": {}}, {"Data": {"InternalRegionQueryAddress": ""}}],
    ids=["no-data", "no-address", "empty-address"],
)
def test_s5_no_query_address_is_final(fake, payload):
    api = HubApi(endpoint=fake.url)
    fake.payload = payload
    assert sent_region(api) is None
    before = fake.snapshot()
    fake.heal()
    for _ in range(3):
        assert sent_region(api) is None
    assert fake.snapshot() == before


def test_s5_no_query_address_after_failure_is_final(fake):
    api = HubApi(endpoint=fake.url)
    fake.mode["info"] = "drop"
    assert sent_region(api) is None
    fake.heal()
    fake.payload = {"Data": {}}
    assert sent_region(api) is None
    before = fake.snapshot()
    fake.heal()
    assert sent_region(api) is None
    assert fake.snapshot() == before


@pytest.mark.parametrize("fail_first", [False, True], ids=["fresh", "after-failure"])
def test_s5_threads_share_one_completed_lookup(fake, fail_first):
    api = HubApi(endpoint=fake.url)
    assert api.downloader is not None
    if fail_first:
        fake.mode["info"] = "drop"
        assert sent_region(api) is None
        fake.heal()
    before = fake.snapshot()
    fake.delay["info"] = 0.1
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: sent_region(api), range(16)))
    assert results == [REGION] * 16
    after = fake.snapshot()
    assert after["info"] - before["info"] == 1
    assert after["region"] - before["region"] == 1


# s6: unchanged behaviour


def test_s6_configured_region_needs_no_lookup(fake, monkeypatch):
    monkeypatch.setenv(constants.ENV_INTRA_CLOUD_REGION, "cn-beijing")
    api = HubApi(endpoint=fake.url)
    assert sent_region(api) == "cn-beijing"
    assert fake.snapshot() == {"info": 0, "region": 0}


def test_s6_disabled_acceleration_means_no_lookup(fake, monkeypatch):
    monkeypatch.setenv(constants.ENV_INTRA_CLOUD_ACCELERATION, "false")
    api = HubApi(endpoint=fake.url)
    assert sent_region(api) is None
    assert fake.snapshot() == {"info": 0, "region": 0}


def test_s6_clients_have_separate_state(fake):
    first = HubApi(endpoint=fake.url)
    fake.mode["info"] = "drop"
    assert sent_region(first) is None
    assert sent_region(first) is None
    fake.heal()
    second = HubApi(endpoint=fake.url)
    assert sent_region(second) == REGION
    assert sent_region(first) is None
