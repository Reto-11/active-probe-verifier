import logging
import math
from contextlib import asynccontextmanager

import anyio
import pytest
from anyio import (
    ClosedResourceError,
    EndOfStream,
    Event,
    create_memory_object_stream,
    create_task_group,
    fail_after,
    sleep,
)

from pycrdt import (
    Awareness,
    Doc,
    Map,
    create_awareness_message,
    create_sync_message,
    create_update_message,
    handle_sync_message,
    is_awareness_disconnect_message,
)
from pycrdt.websocket.yroom import YRoom

MODES = ['context', 'start']


def is_step1(m):
    return len(m) > 1 and m[0] == 0 and m[1] == 0


def is_step2(m):
    return len(m) > 1 and m[0] == 0 and m[1] == 1


def is_update(m):
    return len(m) > 1 and m[0] == 0 and m[1] == 2


def is_awareness(m):
    return len(m) > 0 and m[0] == 1


def update_or_awareness(m):
    return is_update(m) or is_awareness(m)


class CustomDeliveryError(Exception):
    pass


class FakeChannel:
    def __init__(self, path, fail_when=None, make_error=None, fail_delay=0.0, gate=None):
        self.path = path
        self._fail_when = fail_when
        self._make_error = make_error or (lambda: RuntimeError('connection lost'))
        self._fail_delay = fail_delay
        self._gate = gate
        self.attempts = []
        self.messages = []
        self.raised = []
        self.serve_done = False
        self.serve_exc = None
        self._in_send, self._in_recv = create_memory_object_stream(math.inf)

    async def send(self, message):
        message = bytes(message)
        self.attempts.append(message)
        if self._fail_when is not None and self._fail_when(message):
            if self._fail_delay:
                await sleep(self._fail_delay)
            error = self._make_error()
            self.raised.append(error)
            raise error
        if self._gate is not None and not is_step1(message):
            await self._gate.wait()
        await sleep(0)
        self.messages.append(message)

    def __aiter__(self):
        return self

    async def __anext__(self):
        try:
            return await self._in_recv.receive()
        except (EndOfStream, ClosedResourceError):
            self._in_recv.close()
            raise StopAsyncIteration

    async def recv(self):
        return await self.__anext__()

    def push(self, message):
        self._in_send.send_nowait(message)

    def close(self):
        self._in_send.close()

    def dispose(self):
        self._in_send.close()
        self._in_recv.close()


class ClientDoc:
    def __init__(self):
        self.doc = Doc()
        self.map = self.doc.get('map', type=Map)

    def change(self, key, value):
        before = self.doc.get_state()
        self.map[key] = value
        return create_update_message(self.doc.get_update(before))


class ClientAwareness:
    def __init__(self):
        self.doc = Doc()
        self.aw = Awareness(self.doc)
        self.client_id = self.doc.client_id

    def state(self, state):
        self.aw.set_local_state(state)
        return create_awareness_message(self.aw.encode_awareness_update([self.client_id]))

    def leave(self):
        return self.state(None)


class ListHandler(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.records = []

    def emit(self, record):
        self.records.append(record)


def make_logger(name):
    logger = logging.getLogger('yroom_label_suite_s.' + name)
    for h in list(logger.handlers):
        logger.removeHandler(h)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    handler = ListHandler()
    logger.addHandler(handler)
    return logger, handler


def error_records(handler, ch):
    out = []
    for r in handler.records:
        if r.levelno < logging.ERROR:
            continue
        if not isinstance(r.exc_info, tuple) or len(r.exc_info) < 2:
            continue
        if not any(r.exc_info[1] is e for e in ch.raised):
            continue
        if ch.path not in r.getMessage():
            continue
        out.append(r)
    return out


def distinct_logged(handler, ch):
    return len({id(r.exc_info[1]) for r in error_records(handler, ch)})


def map_state(messages):
    doc = Doc()
    ymap = doc.get('map', type=Map)
    for m in messages:
        if is_update(m):
            handle_sync_message(m[1:], doc)
    return ymap.to_py() or {}


def room_state(room):
    return room.ydoc.get('map', type=Map).to_py() or {}


def flatten(exc):
    subs = getattr(exc, 'exceptions', None)
    if subs is None:
        return [exc]
    out = []
    for s in subs:
        out.extend(flatten(s))
    return out


def run(body, timeout=10):
    async def main():
        with fail_after(timeout):
            await body()

    anyio.run(main)


async def until(predicate, timeout=3.0):
    with fail_after(timeout):
        while not predicate():
            await sleep(0.005)


@asynccontextmanager
async def running_room(mode, **kwargs):
    room = YRoom(**kwargs)
    if mode == 'context':
        async with room:
            await room.ydoc_observed.wait()
            yield room
    else:
        async with create_task_group() as tg:
            tg.start_soon(room.start)
            await room.started.wait()
            await room.ydoc_observed.wait()
            try:
                yield room
            finally:
                await room.stop()


async def run_serve(room, ch):
    try:
        await room.serve(ch)
    except Exception as e:
        ch.serve_exc = e
    finally:
        ch.serve_done = True


async def serve_all(tg, room, *channels):
    for ch in channels:
        tg.start_soon(run_serve, room, ch)
    await until(lambda: all(len(ch.attempts) > 0 for ch in channels))
    for ch in channels:
        assert ch in room.clients


def finish(*channels):
    for ch in channels:
        ch.close()


def assert_served(room, *channels):
    for ch in channels:
        assert not ch.serve_done, ch.path
        assert ch.serve_exc is None, ch.path
        assert ch in room.clients, ch.path


# ---------------- S1 ----------------

@pytest.mark.parametrize('mode', MODES)
def test_s1_server_update_reaches_others_when_delivery_fails_at_once(mode):
    async def body():
        broken = FakeChannel('s1-broken-a', fail_when=is_update)
        h1 = FakeChannel('s1-healthy-1')
        h2 = FakeChannel('s1-healthy-2')
        async with running_room(mode) as room:
            room.clients.update({broken, h1, h2})
            ymap = room.ydoc.get('map', type=Map)
            ymap['a'] = '1'
            await until(lambda: map_state(h1.messages) == {'a': '1'} and map_state(h2.messages) == {'a': '1'})
            await until(lambda: len(broken.raised) >= 1)
            await sleep(0.05)
            ymap['b'] = '2'
            ymap['c'] = '3'
            exp = {'a': '1', 'b': '2', 'c': '3'}
            await until(lambda: map_state(h1.messages) == exp and map_state(h2.messages) == exp)
            await sleep(0.05)
            assert map_state(h1.messages) == exp
            assert room_state(room) == exp

    run(body)


@pytest.mark.parametrize('mode', MODES)
def test_s1_server_update_failure_after_waiting(mode):
    async def body():
        broken = FakeChannel('s1-slowfail', fail_when=is_update, make_error=lambda: ConnectionResetError('gone'), fail_delay=0.03)
        h = FakeChannel('s1-healthy')
        async with running_room(mode) as room:
            room.clients.update({broken, h})
            ymap = room.ydoc.get('map', type=Map)
            ymap['a'] = '1'
            await sleep(0.01)
            ymap['b'] = '2'
            await until(lambda: len(broken.raised) >= 2)
            await sleep(0.05)
            ymap['c'] = '3'
            exp = {'a': '1', 'b': '2', 'c': '3'}
            await until(lambda: map_state(h.messages) == exp)
            await sleep(0.08)
            assert map_state(h.messages) == exp

    run(body)


@pytest.mark.parametrize(
    'make_error',
    [lambda: ValueError('bad'), lambda: OSError(32, 'Broken pipe'), lambda: CustomDeliveryError('custom')],
    ids=['valueerror', 'oserror', 'custom'],
)
def test_s1_any_exception_type_is_contained(make_error):
    async def body():
        broken = FakeChannel('s1-typed-broken', fail_when=is_update, make_error=make_error)
        h = FakeChannel('s1-typed-healthy')
        async with running_room('context') as room:
            room.clients.update({broken, h})
            ymap = room.ydoc.get('map', type=Map)
            ymap['a'] = '1'
            ymap['b'] = '2'
            await until(lambda: map_state(h.messages) == {'a': '1', 'b': '2'})
            await until(lambda: len(broken.raised) >= 2)
            await sleep(0.05)
            ymap['c'] = '3'
            await until(lambda: map_state(h.messages) == {'a': '1', 'b': '2', 'c': '3'})

    run(body)


@pytest.mark.parametrize('mode', MODES)
def test_s1_client_update_relayed_when_originator_delivery_fails(mode):
    async def body():
        a = FakeChannel('s1-origin', fail_when=is_update)
        b = FakeChannel('s1-peer-b')
        c = FakeChannel('s1-peer-c')
        cd = ClientDoc()
        async with running_room(mode) as room:
            async with create_task_group() as tg:
                await serve_all(tg, room, a, b, c)
                a.push(cd.change('x', '1'))
                await until(lambda: map_state(b.messages) == {'x': '1'} and map_state(c.messages) == {'x': '1'})
                await until(lambda: len(a.raised) >= 1)
                await sleep(0.05)
                assert_served(room, a, b, c)
                a.push(cd.change('y', '2'))
                exp = {'x': '1', 'y': '2'}
                await until(lambda: room_state(room) == exp)
                await until(lambda: map_state(b.messages) == exp and map_state(c.messages) == exp)
                await sleep(0.05)
                assert_served(room, a, b, c)
                finish(a, b, c)

    run(body)


def test_s1_client_update_relayed_when_other_client_fails_later():
    async def body():
        a = FakeChannel('s1-healthy-origin')
        x = FakeChannel('s1-broken-peer', fail_when=is_update, fail_delay=0.02)
        b = FakeChannel('s1-peer')
        cd = ClientDoc()
        async with running_room('context') as room:
            async with create_task_group() as tg:
                await serve_all(tg, room, a, x, b)
                a.push(cd.change('k1', 'v1'))
                a.push(cd.change('k2', 'v2'))
                exp = {'k1': 'v1', 'k2': 'v2'}
                await until(lambda: map_state(b.messages) == exp)
                await until(lambda: len(x.raised) >= 2)
                await sleep(0.05)
                assert_served(room, a, x, b)
                a.push(cd.change('k3', 'v3'))
                exp['k3'] = 'v3'
                await until(lambda: map_state(b.messages) == exp and room_state(room) == exp)
                assert_served(room, a, x, b)
                finish(a, x, b)

    run(body)


def test_s1_several_broken_clients_many_updates_start_mode():
    async def body():
        b1 = FakeChannel('s1-many-b1', fail_when=is_update)
        b2 = FakeChannel('s1-many-b2', fail_when=is_update, make_error=lambda: ConnectionResetError('x'), fail_delay=0.01)
        h = FakeChannel('s1-many-h')
        async with running_room('start') as room:
            room.clients.update({b1, b2, h})
            ymap = room.ydoc.get('map', type=Map)
            exp = {}
            for i in range(10):
                ymap['k%d' % i] = 'v%d' % i
                exp['k%d' % i] = 'v%d' % i
            await until(lambda: map_state(h.messages) == exp)
            await until(lambda: len(b1.raised) >= 10 and len(b2.raised) >= 10)
            await sleep(0.05)
            ymap['last'] = 'z'
            exp['last'] = 'z'
            await until(lambda: map_state(h.messages) == exp)

    run(body)


def test_s1_room_still_serves_new_client_after_failed_delivery():
    async def body():
        broken = FakeChannel('s1-join-broken', fail_when=is_update)
        h = FakeChannel('s1-join-healthy')
        async with running_room('context') as room:
            room.clients.update({broken, h})
            ymap = room.ydoc.get('map', type=Map)
            ymap['a'] = '1'
            await until(lambda: len(broken.raised) >= 1 and map_state(h.messages) == {'a': '1'})
            await sleep(0.05)
            new = FakeChannel('s1-late-joiner')
            async with create_task_group() as tg:
                await serve_all(tg, room, new)
                ymap['b'] = '2'
                await until(lambda: any(is_update(m) for m in new.messages))
                await until(lambda: map_state(h.messages) == {'a': '1', 'b': '2'})
                assert_served(room, new)
                finish(new)

    run(body)


# ---------------- S2 ----------------

def test_s2_awareness_relayed_when_another_client_delivery_fails():
    async def body():
        a = FakeChannel('s2-origin')
        x = FakeChannel('s2-broken', fail_when=is_awareness)
        b = FakeChannel('s2-peer')
        ca = ClientAwareness()
        async with running_room('context') as room:
            async with create_task_group() as tg:
                await serve_all(tg, room, a, x, b)
                m1 = ca.state({'user': 'alice'})
                a.push(m1)
                await until(lambda: m1 in b.messages)
                await until(lambda: room.awareness.states.get(ca.client_id) == {'user': 'alice'})
                await until(lambda: len(x.raised) >= 1)
                await sleep(0.05)
                assert_served(room, a, x, b)
                m2 = ca.state({'user': 'alice', 'cursor': '7'})
                a.push(m2)
                await until(lambda: m2 in b.messages)
                await until(lambda: room.awareness.states.get(ca.client_id) == {'user': 'alice', 'cursor': '7'})
                await sleep(0.05)
                assert_served(room, a, x, b)
                finish(a, x, b)

    run(body)


def test_s2_awareness_originator_own_delivery_fails_then_sends_update():
    async def body():
        a = FakeChannel('s2-self-broken', fail_when=is_awareness)
        b = FakeChannel('s2-peer-ok')
        ca = ClientAwareness()
        cd = ClientDoc()
        async with running_room('context') as room:
            async with create_task_group() as tg:
                await serve_all(tg, room, a, b)
                m1 = ca.state({'user': 'carol'})
                a.push(m1)
                await until(lambda: m1 in b.messages)
                await until(lambda: room.awareness.states.get(ca.client_id) == {'user': 'carol'})
                await until(lambda: len(a.raised) >= 1)
                await sleep(0.05)
                assert_served(room, a, b)
                a.push(cd.change('after', 'yes'))
                await until(lambda: room_state(room) == {'after': 'yes'})
                await until(lambda: map_state(b.messages) == {'after': 'yes'})
                assert_served(room, a, b)
                finish(a, b)

    run(body)


def test_s2_awareness_failure_after_waiting_custom_error_repeated():
    async def body():
        a = FakeChannel('s2-rep-origin')
        x = FakeChannel('s2-rep-broken', fail_when=is_awareness, make_error=lambda: CustomDeliveryError('nope'), fail_delay=0.02)
        b = FakeChannel('s2-rep-peer')
        ca = ClientAwareness()
        async with running_room('context') as room:
            async with create_task_group() as tg:
                await serve_all(tg, room, a, x, b)
                msgs = [ca.state({'n': str(i)}) for i in range(3)]
                for m in msgs:
                    a.push(m)
                await until(lambda: all(m in b.messages for m in msgs))
                await until(lambda: room.awareness.states.get(ca.client_id) == {'n': '2'})
                await until(lambda: len(x.raised) >= 3)
                await sleep(0.05)
                assert_served(room, a, x, b)
                finish(a, x, b)

    run(body)


def test_s2_leave_relayed_to_others_not_back_when_other_fails():
    async def body():
        a = FakeChannel('s2-leaver')
        x = FakeChannel('s2-leave-broken', fail_when=is_awareness)
        b = FakeChannel('s2-leave-peer')
        ca = ClientAwareness()
        async with running_room('context') as room:
            async with create_task_group() as tg:
                await serve_all(tg, room, a, x, b)
                m1 = ca.state({'user': 'bob'})
                a.push(m1)
                await until(lambda: m1 in b.messages and room.awareness.states.get(ca.client_id) == {'user': 'bob'})
                leave = ca.leave()
                assert is_awareness_disconnect_message(leave[1:])
                a.push(leave)
                await until(lambda: leave in b.messages)
                await until(lambda: ca.client_id not in room.awareness.states)
                await sleep(0.1)
                assert leave not in a.attempts
                assert_served(room, a, x, b)
                finish(a, x, b)

    run(body)


def test_s2_leave_when_originator_awareness_delivery_fails():
    async def body():
        a = FakeChannel('s2-leaver-broken', fail_when=is_awareness, fail_delay=0.01)
        b = FakeChannel('s2-leaver-peer')
        ca = ClientAwareness()
        async with running_room('start') as room:
            async with create_task_group() as tg:
                await serve_all(tg, room, a, b)
                m1 = ca.state({'user': 'dan'})
                leave = ca.leave()
                a.push(m1)
                a.push(leave)
                await until(lambda: m1 in b.messages and leave in b.messages)
                await until(lambda: ca.client_id not in room.awareness.states)
                await until(lambda: len(a.raised) >= 1)
                await sleep(0.1)
                assert leave not in a.attempts
                assert_served(room, a, b)
                finish(a, b)

    run(body)


def test_s2_awareness_from_several_clients_with_two_broken():
    async def body():
        b = FakeChannel('s2-multi-b')
        c = FakeChannel('s2-multi-c')
        x1 = FakeChannel('s2-multi-x1', fail_when=is_awareness)
        x2 = FakeChannel('s2-multi-x2', fail_when=is_awareness, make_error=lambda: OSError('down'), fail_delay=0.02)
        h = FakeChannel('s2-multi-h')
        cb = ClientAwareness()
        cc = ClientAwareness()
        async with running_room('context') as room:
            async with create_task_group() as tg:
                await serve_all(tg, room, b, c, x1, x2, h)
                mb = cb.state({'who': 'b'})
                mc = cc.state({'who': 'c'})
                b.push(mb)
                c.push(mc)
                await until(lambda: mb in h.messages and mc in h.messages)
                await until(lambda: mc in b.messages and mb in c.messages)
                await until(lambda: room.awareness.states.get(cb.client_id) == {'who': 'b'} and room.awareness.states.get(cc.client_id) == {'who': 'c'})
                await until(lambda: len(x1.raised) >= 2 and len(x2.raised) >= 2)
                await sleep(0.05)
                assert_served(room, b, c, x1, x2, h)
                finish(b, c, x1, x2, h)

    run(body)


# ---------------- S3 ----------------

def test_s3_served_client_with_failed_updates_stays_and_gets_later_ones():
    async def body():
        x = FakeChannel('s3-broken', fail_when=is_update)
        h = FakeChannel('s3-healthy')
        async with running_room('context') as room:
            async with create_task_group() as tg:
                await serve_all(tg, room, x, h)
                ymap = room.ydoc.get('map', type=Map)
                for i, key in enumerate(['p', 'q', 'r']):
                    ymap[key] = str(i)
                    await until(lambda: key in map_state(h.messages))
                    await until(lambda: len({m for m in x.attempts if is_update(m)}) >= i + 1)
                    await sleep(0.02)
                    assert_served(room, x, h)
                finish(x, h)

    run(body)


def test_s3_awareness_failure_keeps_client_and_later_awareness_sent():
    async def body():
        b = FakeChannel('s3-aw-origin')
        x = FakeChannel('s3-aw-broken', fail_when=is_awareness)
        cb = ClientAwareness()
        async with running_room('context') as room:
            async with create_task_group() as tg:
                await serve_all(tg, room, b, x)
                m1 = cb.state({'v': '1'})
                b.push(m1)
                await until(lambda: m1 in x.attempts)
                await sleep(0.05)
                assert_served(room, b, x)
                m2 = cb.state({'v': '2'})
                b.push(m2)
                await until(lambda: m2 in x.attempts)
                await sleep(0.02)
                assert_served(room, b, x)
                finish(b, x)

    run(body)


def test_s3_directly_added_client_remains_after_failure():
    async def body():
        broken = FakeChannel('s3-raw-broken', fail_when=is_update)
        h = FakeChannel('s3-raw-healthy')
        async with running_room('start') as room:
            room.clients.update({broken, h})
            ymap = room.ydoc.get('map', type=Map)
            ymap['a'] = '1'
            await until(lambda: len(broken.raised) >= 1)
            await sleep(0.05)
            assert broken in room.clients
            ymap['b'] = '2'
            await until(lambda: len({m for m in broken.attempts if is_update(m)}) >= 2)
            await until(lambda: map_state(h.messages) == {'a': '1', 'b': '2'})
            assert broken in room.clients

    run(body)


def test_s3_transient_failure_then_later_messages_delivered():
    seen = []

    def first_update_only(m):
        if is_update(m):
            seen.append(m)
            return len(seen) == 1
        return False

    async def body():
        x = FakeChannel('s3-transient', fail_when=first_update_only)
        h = FakeChannel('s3-transient-h')
        async with running_room('context') as room:
            async with create_task_group() as tg:
                await serve_all(tg, room, x, h)
                ymap = room.ydoc.get('map', type=Map)
                ymap['a'] = '1'
                await until(lambda: len(x.raised) >= 1)
                await sleep(0.05)
                ymap['b'] = '2'
                ymap['c'] = '3'
                await until(lambda: sum(1 for m in x.messages if is_update(m)) >= 2)
                await until(lambda: map_state(h.messages) == {'a': '1', 'b': '2', 'c': '3'})
                assert_served(room, x, h)
                finish(x, h)

    run(body)


# ---------------- S4 ----------------

def test_s4_update_failures_logged_per_client_not_handled():
    async def body():
        logger, handler = make_logger('s4_update')
        handler_calls = []
        ome_calls = []

        def exc_handler(exc, log):
            handler_calls.append(exc)
            return True

        def ome(exc, message, channel):
            ome_calls.append(exc)
            return True

        b1 = FakeChannel('client-alpha-broken', fail_when=is_update)
        b2 = FakeChannel('client-beta-broken', fail_when=is_update, make_error=lambda: ConnectionResetError('reset'), fail_delay=0.01)
        h = FakeChannel('healthy-gamma')
        async with running_room('context', exception_handler=exc_handler, log=logger) as room:
            room.on_message_error = ome
            room.clients.update({b1, b2, h})
            ymap = room.ydoc.get('map', type=Map)
            ymap['a'] = '1'
            ymap['b'] = '2'
            await until(lambda: map_state(h.messages) == {'a': '1', 'b': '2'})
            await until(lambda: distinct_logged(handler, b1) >= 2 and distinct_logged(handler, b2) >= 2)
            await sleep(0.05)
            assert error_records(handler, h) == []
            assert handler_calls == []
            assert ome_calls == []

    run(body)


def test_s4_awareness_failure_logged_not_handled():
    async def body():
        logger, handler = make_logger('s4_awareness')
        handler_calls = []
        ome_calls = []

        def exc_handler(exc, log):
            handler_calls.append(exc)
            return True

        def ome(exc, message, channel):
            ome_calls.append(exc)
            return True

        b = FakeChannel('s4-aw-origin')
        x = FakeChannel('s4-aw-broken-path', fail_when=is_awareness, make_error=lambda: CustomDeliveryError('aw'))
        cb = ClientAwareness()
        async with running_room('context', exception_handler=exc_handler, log=logger) as room:
            room.on_message_error = ome
            async with create_task_group() as tg:
                await serve_all(tg, room, b, x)
                m = cb.state({'s': '4'})
                b.push(m)
                await until(lambda: distinct_logged(handler, x) >= 1)
                await sleep(0.05)
                assert handler_calls == []
                assert ome_calls == []
                assert_served(room, b, x)
                finish(b, x)

    run(body)


def test_s4_originator_failure_logged_not_handled_start_mode():
    async def body():
        logger, handler = make_logger('s4_origin')
        handler_calls = []
        ome_calls = []

        def exc_handler(exc, log):
            handler_calls.append(exc)
            return True

        def ome(exc, message, channel):
            ome_calls.append(exc)
            return True

        a = FakeChannel('s4-origin-broken-path', fail_when=is_update, make_error=lambda: ConnectionResetError('r'), fail_delay=0.02)
        b = FakeChannel('s4-origin-peer')
        cd = ClientDoc()
        async with running_room('start', exception_handler=exc_handler, log=logger) as room:
            room.on_message_error = ome
            async with create_task_group() as tg:
                await serve_all(tg, room, a, b)
                a.push(cd.change('m', '1'))
                a.push(cd.change('n', '2'))
                await until(lambda: map_state(b.messages) == {'m': '1', 'n': '2'})
                await until(lambda: distinct_logged(handler, a) >= 2)
                await sleep(0.05)
                assert handler_calls == []
                assert ome_calls == []
                assert_served(room, a, b)
                finish(a, b)

    run(body)


# ---------------- S5 ----------------

def test_s5_initial_sync_failure_handled_ends_serve():
    async def body():
        calls = []

        def exc_handler(exc, log):
            calls.append(exc)
            return True

        ch = FakeChannel('s5-step1-handled', fail_when=is_step1)
        async with running_room('context', exception_handler=exc_handler) as room:
            await room.serve(ch)
            assert ch not in room.clients
            assert len(ch.raised) == 1
            assert any(e is ch.raised[0] for c in calls for e in flatten(c))
        ch.dispose()

    run(body)


def test_s5_initial_sync_failure_propagates_without_handler():
    async def body():
        ch = FakeChannel('s5-step1-raw', fail_when=is_step1, make_error=lambda: ConnectionResetError('x'))
        caught = None
        async with running_room('context') as room:
            try:
                await room.serve(ch)
            except Exception as e:
                caught = e
            assert caught is not None
            assert any(e is ch.raised[0] for e in flatten(caught))
            assert ch not in room.clients
        ch.dispose()

    run(body)


def test_s5_initial_sync_failure_propagates_when_handler_returns_false():
    async def body():
        calls = []

        def exc_handler(exc, log):
            calls.append(exc)
            return False

        ch = FakeChannel('s5-step1-false', fail_when=is_step1)
        caught = None
        async with running_room('context', exception_handler=exc_handler) as room:
            try:
                await room.serve(ch)
            except Exception as e:
                caught = e
            assert caught is not None
            assert any(e is ch.raised[0] for e in flatten(caught))
            assert any(e is ch.raised[0] for c in calls for e in flatten(c))
            assert ch not in room.clients
        ch.dispose()

    run(body)


def test_s5_sync_reply_failure_handled_ends_serve():
    async def body():
        calls = []

        def exc_handler(exc, log):
            calls.append(exc)
            return True

        ch = FakeChannel('s5-step2-handled', fail_when=is_step2)
        async with running_room('context', exception_handler=exc_handler) as room:
            async with create_task_group() as tg:
                await serve_all(tg, room, ch)
                ch.push(create_sync_message(Doc()))
                await until(lambda: ch.serve_done)
            assert ch.serve_exc is None
            assert ch not in room.clients
            assert len(ch.raised) >= 1
            assert any(e is ch.raised[0] for c in calls for e in flatten(c))
        ch.dispose()

    run(body)


def test_s5_sync_reply_failure_after_waiting_propagates_without_handler():
    async def body():
        ch = FakeChannel('s5-step2-raw', fail_when=is_step2, make_error=lambda: CustomDeliveryError('late'), fail_delay=0.03)
        async with running_room('context') as room:
            async with create_task_group() as tg:
                await serve_all(tg, room, ch)
                ch.push(create_sync_message(Doc()))
                await until(lambda: ch.serve_done)
            assert ch.serve_exc is not None
            assert any(e is ch.raised[0] for e in flatten(ch.serve_exc))
            assert ch not in room.clients
        ch.dispose()

    run(body)


# ---------------- S6 ----------------

def test_s6_slow_raw_client_does_not_block_others_with_broken():
    async def body():
        gate = Event()
        slow = FakeChannel('s6-slow', gate=gate)
        broken = FakeChannel('s6-broken', fail_when=is_update)
        h = FakeChannel('s6-healthy')
        async with running_room('context') as room:
            room.clients.update({slow, broken, h})
            ymap = room.ydoc.get('map', type=Map)
            exp = {}
            for k in ['a', 'b', 'c']:
                ymap[k] = k.upper()
                exp[k] = k.upper()
                await sleep(0.01)
            await until(lambda: map_state(h.messages) == exp)
            await until(lambda: len(broken.raised) >= 3)
            gate.set()
            await until(lambda: map_state(slow.messages) == exp)

    run(body)


def test_s6_slow_served_client_does_not_block_processing():
    async def body():
        gate = Event()
        a = FakeChannel('s6-origin')
        s = FakeChannel('s6-slow-served', gate=gate)
        x = FakeChannel('s6-broken-served', fail_when=update_or_awareness)
        b = FakeChannel('s6-peer')
        cd = ClientDoc()
        ca = ClientAwareness()
        async with running_room('context') as room:
            async with create_task_group() as tg:
                await serve_all(tg, room, a, s, x, b)
                a.push(cd.change('u1', '1'))
                m = ca.state({'who': 'origin'})
                a.push(m)
                a.push(cd.change('u2', '2'))
                exp = {'u1': '1', 'u2': '2'}
                await until(lambda: room_state(room) == exp)
                await until(lambda: map_state(b.messages) == exp and m in b.messages)
                await until(lambda: room.awareness.states.get(ca.client_id) == {'who': 'origin'})
                await until(lambda: len(x.raised) >= 3)
                gate.set()
                await until(lambda: map_state(s.messages) == exp and m in s.messages)
                assert_served(room, a, s, x, b)
                finish(a, s, x, b)

    run(body)


def test_s6_slow_originator_with_broken_peer():
    async def body():
        gate = Event()
        a = FakeChannel('s6-slow-origin', gate=gate)
        x = FakeChannel('s6-broken-peer', fail_when=is_update, fail_delay=0.01)
        b = FakeChannel('s6-fast-peer')
        cd = ClientDoc()
        async with running_room('start') as room:
            async with create_task_group() as tg:
                await serve_all(tg, room, a, x, b)
                exp = {}
                for i in range(3):
                    a.push(cd.change('k%d' % i, 'v%d' % i))
                    exp['k%d' % i] = 'v%d' % i
                await until(lambda: room_state(room) == exp)
                await until(lambda: map_state(b.messages) == exp)
                await until(lambda: len(x.raised) >= 3)
                assert_served(room, a, x, b)
                gate.set()
                await until(lambda: map_state(a.messages) == exp)
                assert_served(room, a, x, b)
                finish(a, x, b)

    run(body)
