import logging
import uuid
from math import inf

import anyio
import pytest
from anyio import (
    EndOfStream,
    ClosedResourceError,
    create_memory_object_stream,
    create_task_group,
    fail_after,
    sleep,
)

from pycrdt import Doc, Map, create_sync_message, create_update_message, handle_sync_message
from pycrdt.websocket.yroom import YRoom

SYNC = 0
AWARENESS = 1
SYNC_UPDATE = 2


# ---------------------------------------------------------------- helpers


def run(coro_fn, timeout=15):
    async def main():
        with fail_after(timeout):
            await coro_fn()

    anyio.run(main)


async def wait_until(pred, timeout=4.0):
    with fail_after(timeout):
        while not pred():
            await sleep(0.01)


def make_logger():
    class ListHandler(logging.Handler):
        def __init__(self):
            super().__init__(logging.DEBUG)
            self.records = []

        def emit(self, record):
            self.records.append(record)

    logger = logging.getLogger("test-yroom-" + uuid.uuid4().hex)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    handler = ListHandler()
    logger.addHandler(handler)
    return logger, handler


def error_records_for(handler, path, error):
    out = []
    for r in handler.records:
        if r.levelno < logging.ERROR:
            continue
        if path not in r.getMessage():
            continue
        if r.exc_info and r.exc_info[1] is error:
            out.append(r)
    return out


class FakeClient:
    def __init__(self, path, error=None, delay=0, fail_delay=0, ok_sends=0):
        self.path = path
        self.error = error
        self.delay = delay
        self.fail_delay = fail_delay
        self.ok_sends = ok_sends
        self.attempts = 0
        self.messages = []

    @property
    def sent(self):
        return self.messages

    async def send(self, message):
        self.attempts += 1
        if self.error is not None and self.attempts > self.ok_sends:
            if self.fail_delay:
                await sleep(self.fail_delay)
            raise self.error
        await sleep(self.delay)
        self.messages.append(message)

    def updates(self):
        return [m for m in self.messages if m[:2] == bytes([SYNC, SYNC_UPDATE])]


class Chan(FakeClient):
    def __init__(self, path, **kw):
        super().__init__(path, **kw)
        self._tx, self._rx = create_memory_object_stream(inf)

    def feed(self, message):
        self._tx.send_nowait(message)

    def close(self):
        self._tx.close()

    def __aiter__(self):
        return self

    async def __anext__(self):
        try:
            return await self._rx.receive()
        except (EndOfStream, ClosedResourceError):
            raise StopAsyncIteration


class Producer:
    """Makes update messages like a remote client would."""

    def __init__(self):
        self.doc = Doc()
        self.map = self.doc.get("map", type=Map)

    def set(self, key, value):
        state = self.doc.get_state()
        self.map[key] = value
        return create_update_message(self.doc.get_update(state))


def varuint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def awareness_message(client_id, clock, state_json):
    s = state_json.encode()
    payload = varuint(1) + varuint(client_id) + varuint(clock) + varuint(len(s)) + s
    return bytes([AWARENESS]) + varuint(len(payload)) + payload


def awareness_states(room):
    aw = room.awareness
    for name in ("states", "get_states"):
        attr = getattr(aw, name, None)
        if attr is None:
            continue
        return attr() if callable(attr) else attr
    raise AssertionError("cannot read awareness states")


def doc_from(messages):
    doc = Doc()
    for m in messages:
        if m[:2] == bytes([SYNC, SYNC_UPDATE]):
            handle_sync_message(m[1:], doc)
    return doc


def map_value(doc, key):
    return doc.get("map", type=Map)[key]


async def start_serve(tg, room, chan, done=None):
    async def runner():
        try:
            await room.serve(chan)
        finally:
            if done is not None:
                done.append(chan.path)

    tg.start_soon(runner)
    await wait_until(lambda: chan in room.clients and len(chan.messages) >= 1)


def flatten(exc):
    subs = getattr(exc, "exceptions", None)
    if subs:
        for e in subs:
            yield from flatten(e)
    else:
        yield exc


def contains(exc, target):
    return any(e is target for e in flatten(exc))


class Custom(Exception):
    pass


ERRORS = [
    RuntimeError("connection lost"),
    ConnectionResetError("gone"),
    ValueError("bad"),
    OSError("os"),
    Custom("custom"),
]
ERROR_IDS = ["runtime", "connreset", "value", "oserror", "custom"]


# ------------------------------------------------- server-side updates


@pytest.mark.parametrize("error", ERRORS, ids=ERROR_IDS)
@pytest.mark.parametrize("fail_delay", [0, 0.05])
def test_updates_reach_healthy_client(error, fail_delay):
    async def main():
        broken = FakeClient("broken", error, fail_delay=fail_delay)
        healthy = FakeClient("healthy")
        async with YRoom() as room:
            await room.ydoc_observed.wait()
            room.clients.update({broken, healthy})
            ymap = room.ydoc.get("map", type=Map)
            for i in range(4):
                ymap[f"k{i}"] = str(i)
                await sleep(0.05)
            await wait_until(lambda: len(healthy.updates()) >= 4)
            doc = doc_from(healthy.messages)
            for i in range(4):
                assert map_value(doc, f"k{i}") == str(i)

    run(main)


def test_issue_example_room_not_torn_down():
    class Broken:
        path = "broken"

        async def send(self, message):
            raise RuntimeError("connection lost")

    async def main():
        healthy = FakeClient("healthy")
        async with YRoom() as room:
            await room.ydoc_observed.wait()
            room.clients.update({Broken(), healthy})
            room.ydoc.get("map", type=Map)["key"] = "value"
            await sleep(0.3)
            room.ydoc.get("map", type=Map)["key2"] = "value2"
            await sleep(0.3)
            assert len(healthy.updates()) == 2

    run(main)


def test_new_client_can_join_after_failure():
    async def main():
        broken = FakeClient("broken", RuntimeError("x"))
        async with YRoom() as room:
            await room.ydoc_observed.wait()
            room.clients.add(broken)
            ymap = room.ydoc.get("map", type=Map)
            ymap["a"] = "1"
            await sleep(0.1)
            late = FakeClient("late")
            room.clients.add(late)
            ymap["b"] = "2"
            await wait_until(lambda: len(late.updates()) >= 1)
            assert map_value(doc_from(late.messages), "b") == "2"

    run(main)


@pytest.mark.parametrize("fail_delay", [0, 0.05])
def test_failed_client_stays_in_clients_and_is_retried(fail_delay):
    async def main():
        broken = FakeClient("broken", RuntimeError("x"), fail_delay=fail_delay)
        healthy = FakeClient("healthy")
        async with YRoom() as room:
            await room.ydoc_observed.wait()
            room.clients.update({broken, healthy})
            ymap = room.ydoc.get("map", type=Map)
            for i in range(3):
                ymap[f"k{i}"] = "v"
                await sleep(0.1)
            await wait_until(lambda: broken.attempts >= 3)
            assert broken in room.clients
            assert healthy in room.clients

    run(main)


@pytest.mark.parametrize("fail_delay", [0, 0.05])
def test_failure_logged_with_path_and_exc_info(fail_delay):
    async def main():
        logger, handler = make_logger()
        error = ConnectionResetError("gone")
        broken = FakeClient("some/broken/path", error, fail_delay=fail_delay)
        healthy = FakeClient("healthy")
        async with YRoom(log=logger) as room:
            await room.ydoc_observed.wait()
            room.clients.update({broken, healthy})
            ymap = room.ydoc.get("map", type=Map)
            ymap["a"] = "1"
            await sleep(0.1)
            ymap["b"] = "2"
            await wait_until(lambda: len(error_records_for(handler, "some/broken/path", error)) >= 2)

    run(main)


def test_healthy_client_failures_not_logged_as_errors_for_its_path():
    async def main():
        logger, handler = make_logger()
        broken = FakeClient("broken-path", RuntimeError("x"))
        healthy = FakeClient("healthy-path")
        async with YRoom(log=logger) as room:
            await room.ydoc_observed.wait()
            room.clients.update({broken, healthy})
            room.ydoc.get("map", type=Map)["a"] = "1"
            await wait_until(lambda: len(healthy.updates()) == 1)
            await sleep(0.1)
            bad = [
                r
                for r in handler.records
                if r.levelno >= logging.ERROR and "healthy-path" in r.getMessage()
            ]
            assert bad == []

    run(main)


def test_handlers_not_called_for_failed_update_delivery():
    async def main():
        calls = []
        msg_calls = []

        def handler(*args):
            calls.append(args)
            return True

        def on_msg_err(*args):
            msg_calls.append(args)
            return True

        broken = FakeClient("broken", RuntimeError("x"))
        healthy = FakeClient("healthy")
        async with YRoom(exception_handler=handler, on_message_error=on_msg_err) as room:
            await room.ydoc_observed.wait()
            room.clients.update({broken, healthy})
            room.ydoc.get("map", type=Map)["a"] = "1"
            await wait_until(lambda: len(healthy.updates()) == 1)
            await sleep(0.1)
        assert calls == []
        assert msg_calls == []

    run(main)


def test_start_stop_variant():
    async def main():
        broken = FakeClient("broken", RuntimeError("x"))
        delayed = FakeClient("delayed", ValueError("y"), fail_delay=0.05)
        healthy = FakeClient("healthy")
        room = YRoom()
        async with create_task_group() as tg:
            await tg.start(room.start)
            await room.ydoc_observed.wait()
            room.clients.update({broken, delayed, healthy})
            ymap = room.ydoc.get("map", type=Map)
            ymap["a"] = "1"
            await sleep(0.1)
            ymap["b"] = "2"
            await wait_until(lambda: len(healthy.updates()) >= 2)
            await room.stop()

    run(main)


def test_many_clients_some_broken():
    async def main():
        broken = [
            FakeClient(f"b{i}", ERRORS[i % len(ERRORS)], fail_delay=0.02 * (i % 2))
            for i in range(30)
        ]
        healthy = [FakeClient(f"h{i}") for i in range(30)]
        async with YRoom() as room:
            await room.ydoc_observed.wait()
            room.clients.update(set(broken) | set(healthy))
            ymap = room.ydoc.get("map", type=Map)
            for i in range(5):
                ymap[f"k{i}"] = str(i)
                await sleep(0.03)
            await wait_until(lambda: all(len(h.updates()) >= 5 for h in healthy))
            for h in healthy:
                doc = doc_from(h.messages)
                assert map_value(doc, "k4") == "4"
            assert all(b in room.clients for b in broken)

    run(main)


def test_all_clients_broken_then_healthy_joins():
    async def main():
        broken = [FakeClient(f"b{i}", RuntimeError("x")) for i in range(3)]
        async with YRoom() as room:
            await room.ydoc_observed.wait()
            room.clients.update(broken)
            ymap = room.ydoc.get("map", type=Map)
            ymap["a"] = "1"
            await sleep(0.1)
            healthy = FakeClient("healthy")
            room.clients.add(healthy)
            ymap["b"] = "2"
            await wait_until(lambda: len(healthy.updates()) >= 1)

    run(main)


def test_large_update_delivered():
    async def main():
        broken = FakeClient("broken", RuntimeError("x"))
        healthy = FakeClient("healthy")
        big = "x" * 300_000
        async with YRoom() as room:
            await room.ydoc_observed.wait()
            room.clients.update({broken, healthy})
            room.ydoc.get("map", type=Map)["big"] = big
            await wait_until(lambda: len(healthy.updates()) >= 1)
            assert map_value(doc_from(healthy.messages), "big") == big

    run(main)


def test_many_rapid_updates():
    async def main():
        broken = FakeClient("broken", RuntimeError("x"))
        healthy = FakeClient("healthy")
        async with YRoom() as room:
            await room.ydoc_observed.wait()
            room.clients.update({broken, healthy})
            ymap = room.ydoc.get("map", type=Map)
            for i in range(40):
                ymap[f"k{i}"] = i
                if i % 5 == 0:
                    await sleep(0)
            await sleep(0.2)
            await wait_until(lambda: map_exists(healthy, "k39"))

    def map_exists(client, key):
        doc = doc_from(client.messages)
        return doc.get("map", type=Map).get(key) == 39

    run(main)


def test_baseline_no_failures():
    async def main():
        a, b = FakeClient("a"), FakeClient("b")
        async with YRoom() as room:
            await room.ydoc_observed.wait()
            room.clients.update({a, b})
            room.ydoc.get("map", type=Map)["k"] = "v"
            await wait_until(lambda: len(a.updates()) == 1 and len(b.updates()) == 1)
            assert a.updates() == b.updates()

    run(main)


def test_slow_failing_delivery_does_not_hold_up_others():
    async def main():
        broken = FakeClient("broken", RuntimeError("x"), fail_delay=0.6)
        healthy = FakeClient("healthy")
        async with YRoom() as room:
            await room.ydoc_observed.wait()
            room.clients.update({broken, healthy})
            ymap = room.ydoc.get("map", type=Map)
            ymap["a"] = "1"
            await sleep(0.02)
            ymap["b"] = "2"
            await wait_until(lambda: len(healthy.updates()) >= 2, timeout=0.5)

    run(main)


def test_slow_client_not_blocking_and_catches_up_despite_failure():
    async def main():
        broken = FakeClient("broken", RuntimeError("x"))
        slow = FakeClient("slow", delay=0.5)
        healthy = FakeClient("healthy")
        async with YRoom() as room:
            await room.ydoc_observed.wait()
            room.clients.update({broken, slow, healthy})
            ymap = room.ydoc.get("map", type=Map)
            ymap["a"] = "1"
            await sleep(0.02)
            ymap["b"] = "2"
            await wait_until(lambda: len(healthy.updates()) >= 2, timeout=0.4)
            assert len(slow.updates()) < 2
            await wait_until(lambda: len(slow.updates()) >= 2, timeout=3)
            doc = doc_from(slow.messages)
            assert map_value(doc, "a") == "1" and map_value(doc, "b") == "2"

    run(main)


def test_slow_client_catches_up_when_failure_is_delayed():
    async def main():
        broken = FakeClient("broken", RuntimeError("x"), fail_delay=0.1)
        slow = FakeClient("slow", delay=0.3)
        async with YRoom() as room:
            await room.ydoc_observed.wait()
            room.clients.update({broken, slow})
            room.ydoc.get("map", type=Map)["a"] = "1"
            await wait_until(lambda: len(slow.updates()) >= 1, timeout=3)

    run(main)


# -------------------------------- client-originated updates via serve


@pytest.mark.parametrize("fail_delay", [0, 0.05])
def test_client_update_relayed_despite_broken_client(fail_delay):
    async def main():
        broken = FakeClient("broken", RuntimeError("x"), fail_delay=fail_delay)
        healthy = FakeClient("healthy")
        a = Chan("a")
        done = []
        async with YRoom() as room:
            await room.ydoc_observed.wait()
            room.clients.update({broken, healthy})
            async with create_task_group() as tg:
                await start_serve(tg, room, a, done)
                prod = Producer()
                a.feed(prod.set("k1", "v1"))
                await wait_until(lambda: len(healthy.updates()) >= 1)
                a.feed(prod.set("k2", "v2"))
                await wait_until(lambda: len(healthy.updates()) >= 2)
                assert room.ydoc.get("map", type=Map)["k2"] == "v2"
                await wait_until(lambda: len(a.updates()) >= 2)
                assert a in room.clients and not done
                tg.cancel_scope.cancel()

    run(main)


@pytest.mark.parametrize("error", ERRORS[:3], ids=ERROR_IDS[:3])
@pytest.mark.parametrize("fail_delay", [0, 0.05])
def test_originator_delivery_failure_keeps_it_served(error, fail_delay):
    async def main():
        logger, handler = make_logger()
        a = Chan("origin-path", error=error, fail_delay=fail_delay, ok_sends=1)
        healthy = FakeClient("healthy")
        done = []
        async with YRoom(log=logger) as room:
            await room.ydoc_observed.wait()
            room.clients.add(healthy)
            async with create_task_group() as tg:
                await start_serve(tg, room, a, done)
                prod = Producer()
                for i in range(3):
                    a.feed(prod.set(f"k{i}", str(i)))
                    await sleep(0.05)
                await wait_until(lambda: len(healthy.updates()) >= 3)
                ymap = room.ydoc.get("map", type=Map)
                assert ymap["k0"] == "0" and ymap["k2"] == "2"
                await wait_until(
                    lambda: len(error_records_for(handler, "origin-path", error)) >= 1
                )
                assert a in room.clients
                assert not done
                tg.cancel_scope.cancel()

    run(main)


def test_originator_still_receives_later_server_updates_after_failure():
    async def main():
        # only the first relayed message back to originator fails
        class Flaky(Chan):
            async def send(self, message):
                self.attempts += 1
                if self.attempts == 2:
                    raise RuntimeError("blip")
                await sleep(0)
                self.messages.append(message)

        a = Flaky("a")
        async with YRoom() as room:
            await room.ydoc_observed.wait()
            async with create_task_group() as tg:
                await start_serve(tg, room, a)
                prod = Producer()
                a.feed(prod.set("k1", "1"))
                await sleep(0.1)
                room.ydoc.get("map", type=Map)["srv"] = "x"
                await wait_until(lambda: len(a.updates()) >= 1)
                assert map_value(doc_from(a.messages), "srv") == "x"
                tg.cancel_scope.cancel()

    run(main)


def test_served_broken_client_stays_and_keeps_being_served():
    async def main():
        b = Chan("b", error=RuntimeError("x"), ok_sends=1)
        a = Chan("a")
        c = FakeClient("c")
        done = []
        async with YRoom() as room:
            await room.ydoc_observed.wait()
            room.clients.add(c)
            async with create_task_group() as tg:
                await start_serve(tg, room, b, done)
                await start_serve(tg, room, a, done)
                pa = Producer()
                a.feed(pa.set("fromA", "1"))
                await wait_until(lambda: len(c.updates()) >= 1)
                await wait_until(lambda: len(a.updates()) >= 1)
                pb = Producer()
                b.feed(pb.set("fromB", "2"))
                await wait_until(lambda: len(c.updates()) >= 2)
                ymap = room.ydoc.get("map", type=Map)
                assert ymap["fromA"] == "1" and ymap["fromB"] == "2"
                assert b in room.clients and a in room.clients
                assert not done
                assert b.attempts >= 3
                tg.cancel_scope.cancel()

    run(main)


def test_client_update_failure_not_sent_to_handlers():
    async def main():
        calls = []

        def handler(*args):
            calls.append(args)
            return True

        def on_err(*args):
            calls.append(args)
            return True

        broken = FakeClient("broken", RuntimeError("x"))
        a = Chan("a", error=RuntimeError("y"), ok_sends=1)
        async with YRoom(exception_handler=handler, on_message_error=on_err) as room:
            await room.ydoc_observed.wait()
            room.clients.add(broken)
            async with create_task_group() as tg:
                await start_serve(tg, room, a)
                prod = Producer()
                a.feed(prod.set("k", "v"))
                await wait_until(lambda: room.ydoc.get("map", type=Map).get("k") == "v")
                await sleep(0.15)
                tg.cancel_scope.cancel()
        assert calls == []

    run(main)


# ---------------------------------------------------------- awareness


@pytest.mark.parametrize("fail_delay", [0, 0.05])
def test_awareness_relayed_despite_broken_clients(fail_delay):
    async def main():
        brokens = [FakeClient(f"b{i}", RuntimeError("x"), fail_delay=fail_delay) for i in range(10)]
        healthy = [FakeClient(f"h{i}") for i in range(3)]
        a = Chan("a")
        done = []
        async with YRoom() as room:
            await room.ydoc_observed.wait()
            room.clients.update(set(brokens) | set(healthy))
            async with create_task_group() as tg:
                await start_serve(tg, room, a, done)
                msg = awareness_message(424242, 1, '{"user":"alice"}')
                a.feed(msg)
                await wait_until(lambda: all(msg in h.messages for h in healthy))
                await wait_until(lambda: msg in a.messages)
                assert 424242 in awareness_states(room)
                # originator continues to be served
                prod = Producer()
                a.feed(prod.set("k", "v"))
                await wait_until(lambda: room.ydoc.get("map", type=Map).get("k") == "v")
                assert a in room.clients and not done
                assert all(b in room.clients for b in brokens)
                tg.cancel_scope.cancel()

    run(main)


def test_awareness_failure_logged_not_handled():
    async def main():
        logger, handler = make_logger()
        calls = []

        def eh(*args):
            calls.append(args)
            return True

        def on_err(*args):
            calls.append(args)
            return True

        error = ConnectionResetError("gone")
        broken = FakeClient("broken-aw", error)
        a = Chan("a")
        async with YRoom(log=logger, exception_handler=eh, on_message_error=on_err) as room:
            await room.ydoc_observed.wait()
            room.clients.add(broken)
            async with create_task_group() as tg:
                await start_serve(tg, room, a)
                a.feed(awareness_message(777, 1, '{"n":1}'))
                await wait_until(lambda: len(error_records_for(handler, "broken-aw", error)) >= 1)
                await sleep(0.1)
                tg.cancel_scope.cancel()
        assert calls == []

    run(main)


def test_awareness_originator_echo_failure_keeps_it_served():
    async def main():
        logger, handler = make_logger()
        error = RuntimeError("echo fail")
        a = Chan("origin-aw", error=error, ok_sends=1)
        healthy = FakeClient("healthy")
        done = []
        async with YRoom(log=logger) as room:
            await room.ydoc_observed.wait()
            room.clients.add(healthy)
            async with create_task_group() as tg:
                await start_serve(tg, room, a, done)
                m1 = awareness_message(555, 1, '{"a":1}')
                a.feed(m1)
                await wait_until(lambda: m1 in healthy.messages)
                m2 = awareness_message(555, 2, '{"a":2}')
                a.feed(m2)
                await wait_until(lambda: m2 in healthy.messages)
                prod = Producer()
                a.feed(prod.set("k", "v"))
                await wait_until(lambda: room.ydoc.get("map", type=Map).get("k") == "v")
                assert a in room.clients and not done
                await wait_until(lambda: len(error_records_for(handler, "origin-aw", error)) >= 1)
                tg.cancel_scope.cancel()

    run(main)


def test_awareness_leave_announcement():
    async def main():
        broken = FakeClient("broken", RuntimeError("x"))
        broken2 = FakeClient("broken2", ValueError("y"), fail_delay=0.03)
        healthy = FakeClient("healthy")
        a = Chan("a")
        done = []
        async with YRoom() as room:
            await room.ydoc_observed.wait()
            room.clients.update({broken, broken2, healthy})
            async with create_task_group() as tg:
                await start_serve(tg, room, a, done)
                join = awareness_message(31337, 1, '{"user":"bob"}')
                a.feed(join)
                await wait_until(lambda: join in healthy.messages)
                await wait_until(lambda: join in a.messages)
                assert 31337 in awareness_states(room)
                leave = awareness_message(31337, 2, "null")
                a.feed(leave)
                await wait_until(lambda: leave in healthy.messages)
                await sleep(0.1)
                # leave is not echoed back to its sender
                assert leave not in a.messages
                assert 31337 not in awareness_states(room)
                # sender still served
                prod = Producer()
                a.feed(prod.set("after", "leave"))
                await wait_until(lambda: room.ydoc.get("map", type=Map).get("after") == "leave")
                assert a in room.clients and not done
                tg.cancel_scope.cancel()

    run(main)


def test_awareness_later_messages_still_delivered_after_failure():
    async def main():
        broken = FakeClient("broken", RuntimeError("x"))
        healthy = FakeClient("healthy")
        a = Chan("a")
        async with YRoom() as room:
            await room.ydoc_observed.wait()
            room.clients.update({broken, healthy})
            async with create_task_group() as tg:
                await start_serve(tg, room, a)
                msgs = [awareness_message(9000, i + 1, '{"i":%d}' % i) for i in range(5)]
                for m in msgs:
                    a.feed(m)
                    await sleep(0.02)
                await wait_until(lambda: all(m in healthy.messages for m in msgs))
                assert broken in room.clients
                assert broken.attempts >= 5
                tg.cancel_scope.cancel()

    run(main)


def test_awareness_slow_client_catches_up_despite_failure():
    async def main():
        broken = FakeClient("broken", RuntimeError("x"))
        slow = FakeClient("slow", delay=0.3)
        healthy = FakeClient("healthy")
        a = Chan("a")
        async with YRoom() as room:
            await room.ydoc_observed.wait()
            room.clients.update({broken, slow, healthy})
            async with create_task_group() as tg:
                await start_serve(tg, room, a)
                m1 = awareness_message(1234, 1, '{"x":1}')
                m2 = awareness_message(1234, 2, '{"x":2}')
                a.feed(m1)
                a.feed(m2)
                await wait_until(lambda: m1 in healthy.messages and m2 in healthy.messages, timeout=0.25)
                await wait_until(lambda: m1 in slow.messages and m2 in slow.messages, timeout=3)
                tg.cancel_scope.cancel()

    run(main)


def test_start_stop_with_serve_and_awareness():
    async def main():
        broken = FakeClient("broken", RuntimeError("x"))
        healthy = FakeClient("healthy")
        a = Chan("a")
        room = YRoom()
        async with create_task_group() as tg:
            await tg.start(room.start)
            await room.ydoc_observed.wait()
            room.clients.update({broken, healthy})
            await start_serve(tg, room, a)
            msg = awareness_message(2468, 1, '{"u":1}')
            a.feed(msg)
            await wait_until(lambda: msg in healthy.messages)
            prod = Producer()
            a.feed(prod.set("k", "v"))
            await wait_until(lambda: len(healthy.updates()) >= 1)
            assert a in room.clients
            a.close()
            await wait_until(lambda: a not in room.clients)
            await room.stop()

    run(main)


# ------------------------------------------------- must stay unchanged


def test_initial_sync_failure_goes_to_handler():
    async def main():
        error = RuntimeError("initial")
        seen = []

        def handler(exc, *args):
            seen.append(exc)
            return True

        chan = Chan("c", error=error)
        async with YRoom(exception_handler=handler) as room:
            await room.ydoc_observed.wait()
            await room.serve(chan)
            assert chan not in room.clients
            assert len(seen) == 1
            assert contains(seen[0], error)

    run(main)


def test_initial_sync_failure_propagates_without_handler_true():
    async def main():
        error = RuntimeError("initial")
        seen = []

        def handler(exc, *args):
            seen.append(exc)
            return False

        chan = Chan("c", error=error)
        async with YRoom(exception_handler=handler) as room:
            await room.ydoc_observed.wait()
            with pytest.raises(BaseException) as ei:
                await room.serve(chan)
            assert contains(ei.value, error)
            assert chan not in room.clients
            assert len(seen) == 1

    run(main)


def test_initial_sync_failure_propagates_with_no_handler():
    async def main():
        error = ConnectionResetError("initial")
        chan = Chan("c", error=error)
        async with YRoom() as room:
            await room.ydoc_observed.wait()
            with pytest.raises(BaseException) as ei:
                await room.serve(chan)
            assert contains(ei.value, error)
            assert chan not in room.clients

    run(main)


def test_sync_reply_failure_ends_serve_and_goes_to_handler():
    async def main():
        error = RuntimeError("reply")
        seen = []

        def handler(exc, *args):
            seen.append(exc)
            return True

        chan = Chan("c", error=error, ok_sends=1)
        async with YRoom(exception_handler=handler) as room:
            await room.ydoc_observed.wait()
            chan.feed(create_sync_message(Doc()))
            await room.serve(chan)
            assert chan not in room.clients
            assert len(seen) == 1
            assert contains(seen[0], error)

    run(main)


def test_sync_reply_failure_propagates_when_not_handled():
    async def main():
        error = RuntimeError("reply")
        chan = Chan("c", error=error, ok_sends=1)
        async with YRoom() as room:
            await room.ydoc_observed.wait()
            chan.feed(create_sync_message(Doc()))
            with pytest.raises(BaseException) as ei:
                await room.serve(chan)
            assert contains(ei.value, error)
            assert chan not in room.clients

    run(main)


def test_sync_reply_failure_logged_nowhere_as_relay_error_but_others_unaffected():
    async def main():
        error = RuntimeError("reply")
        healthy = FakeClient("healthy")
        chan = Chan("c", error=error, ok_sends=1)
        async with YRoom(exception_handler=lambda *a: True) as room:
            await room.ydoc_observed.wait()
            room.clients.add(healthy)
            chan.feed(create_sync_message(Doc()))
            await room.serve(chan)
            room.ydoc.get("map", type=Map)["k"] = "v"
            await wait_until(lambda: len(healthy.updates()) == 1)

    run(main)


def test_normal_serve_sync_exchange():
    async def main():
        a = Chan("a")
        async with YRoom() as room:
            await room.ydoc_observed.wait()
            room.ydoc.get("map", type=Map)["pre"] = "existing"
            async with create_task_group() as tg:
                await start_serve(tg, room, a)
                assert a.messages[0][0] == SYNC
                a.feed(create_sync_message(Doc()))
                await wait_until(lambda: len(a.messages) >= 2)
                client_doc = Doc()
                for m in a.messages:
                    if m[0] == SYNC:
                        handle_sync_message(m[1:], client_doc)
                assert map_value(client_doc, "pre") == "existing"
                tg.cancel_scope.cancel()

    run(main)


def test_client_removed_when_its_serve_ends():
    async def main():
        a = Chan("a")
        async with YRoom() as room:
            await room.ydoc_observed.wait()
            async with create_task_group() as tg:
                await start_serve(tg, room, a)
                assert a in room.clients
                a.close()
                await wait_until(lambda: a not in room.clients)

    run(main)


def test_serve_ending_for_broken_client_removes_it():
    async def main():
        b = Chan("b", error=RuntimeError("x"), ok_sends=1)
        healthy = FakeClient("healthy")
        async with YRoom() as room:
            await room.ydoc_observed.wait()
            room.clients.add(healthy)
            async with create_task_group() as tg:
                await start_serve(tg, room, b)
                room.ydoc.get("map", type=Map)["k"] = "v"
                await wait_until(lambda: len(healthy.updates()) >= 1)
                await sleep(0.1)
                assert b in room.clients
                b.close()
                await wait_until(lambda: b not in room.clients)
                assert healthy in room.clients

    run(main)
