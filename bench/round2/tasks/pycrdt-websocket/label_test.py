import asyncio
import logging
from contextlib import asynccontextmanager

import anyio
import pytest
from anyio import create_task_group, fail_after, sleep

from pycrdt import (
    Doc,
    Map,
    create_awareness_message,
    create_sync_message,
    create_update_message,
    handle_sync_message,
)
from pycrdt.websocket.yroom import YRoom


class ClientGone(Exception):
    pass


ERRORS = [RuntimeError, ConnectionResetError, ValueError, anyio.ClosedResourceError, ClientGone]
MODES = ['context', 'start_stop']


# Wire format: first byte 0 is sync, 1 is awareness.
# For sync, second byte 0 is step 1, 1 is step 2, 2 is an update.
def is_step1(message):
    return message[0] == 0 and message[1] == 0


def is_step2(message):
    return message[0] == 0 and message[1] == 1


def is_update(message):
    return message[0] == 0 and message[1] == 2


def is_awareness(message):
    return message[0] == 1


def is_relayed(message):
    return is_update(message) or is_awareness(message)


class Client:
    def __init__(self, path, error=None, when=is_relayed, late=False, times=None, gate=None):
        self.path = path
        self.error = error
        self.when = when
        self.late = late
        self.times = times
        self.gate = gate
        self.failed = 0
        self.messages = []
        self.incoming = asyncio.Queue()

    def push(self, message):
        self.incoming.put_nowait(message)

    def close(self):
        self.incoming.put_nowait(None)

    def __aiter__(self):
        return self

    async def __anext__(self):
        message = await self.incoming.get()
        if message is None:
            raise StopAsyncIteration()
        return message

    async def recv(self):
        return await self.__anext__()

    async def send(self, message):
        if self.when(message):
            if self.gate is not None:
                await self.gate.wait()
            if self.error is not None and (self.times is None or self.failed < self.times):
                self.failed += 1
                if self.late:
                    await sleep(0.005)
                raise self.error
        await sleep(0)
        self.messages.append(message)

    @property
    def awareness(self):
        return [m for m in self.messages if is_awareness(m)]

    @property
    def content(self):
        doc = Doc()
        ymap = doc.get('map', type=Map)
        for message in self.messages:
            if is_update(message):
                handle_sync_message(message[1:], doc)
        return ymap.to_py() or {}


def awareness_message(clock, state, client_id=42):
    data = state.encode()
    assert len(data) < 128
    return create_awareness_message(bytes([1, client_id, clock, len(data)]) + data)


def update_message(key, value):
    doc = Doc()
    doc.get('map', type=Map)[key] = value
    return create_update_message(doc.get_update())


def content_of(room):
    return room.ydoc.get('map', type=Map).to_py() or {}


async def until(condition):
    with fail_after(2):
        while not condition():
            await sleep(0.002)


def run(function):
    async def main():
        with fail_after(5):
            await function()

    anyio.run(main)


@asynccontextmanager
async def running(room, mode='context'):
    if mode == 'context':
        async with room:
            await room.ydoc_observed.wait()
            await sleep(0.01)
            yield
    else:
        async with create_task_group() as tg:
            tg.start_soon(room.start)
            await room.started.wait()
            await room.ydoc_observed.wait()
            await sleep(0.01)
            yield
            await room.stop()


@asynccontextmanager
async def serving(room, *clients):
    async with create_task_group() as tg:
        for client in clients:
            tg.start_soon(room.serve, client)
        await until(lambda: all(any(is_step1(m) for m in c.messages) for c in clients))
        yield
        for client in clients:
            client.close()


def bad_pair(error_type=RuntimeError):
    return [
        Client('bad-now', error_type('boom')),
        Client('bad-late', error_type('boom'), late=True),
    ]


async def check_server_updates(mode, error_type):
    room = YRoom()
    good = [Client('good1'), Client('good2')]
    bad = bad_pair(error_type)
    async with running(room, mode):
        async with serving(room, *good, *bad):
            expected = {}
            for i in range(3):
                room.ydoc.get('map', type=Map)[f'k{i}'] = f'v{i}'
                expected[f'k{i}'] = f'v{i}'
                await until(lambda: all(c.content == expected for c in good))
                await until(lambda: all(c.failed > i for c in bad))
                await sleep(0.02)


@pytest.mark.parametrize('mode', MODES)
def test_s1_server_updates_run_modes(mode):
    run(lambda: check_server_updates(mode, RuntimeError))


@pytest.mark.parametrize('error_type', ERRORS)
def test_s1_server_updates_any_exception(error_type):
    run(lambda: check_server_updates('context', error_type))


@pytest.mark.parametrize('mode', MODES)
def test_s1_client_updates_reach_other_clients(mode):
    async def main():
        room = YRoom()
        sender, good = Client('sender'), Client('good')
        async with running(room, mode):
            async with serving(room, sender, good, *bad_pair()):
                sender.push(update_message('a', '1'))
                await until(lambda: good.content == {'a': '1'})
                await sleep(0.02)
                sender.push(update_message('b', '2'))
                expected = {'a': '1', 'b': '2'}
                await until(lambda: good.content == expected)
                await until(lambda: sender.content == expected)
                assert content_of(room) == expected
                assert sender in room.clients

    run(main)


@pytest.mark.parametrize('late', [False, True])
def test_s1_originator_own_delivery_fails(late):
    async def main():
        room = YRoom()
        sender = Client('sender', RuntimeError('boom'), late=late)
        good = Client('good')
        async with running(room):
            async with serving(room, sender, good):
                sender.push(update_message('a', '1'))
                await until(lambda: good.content == {'a': '1'} and sender.failed)
                await sleep(0.02)
                assert sender in room.clients
                sender.push(update_message('b', '2'))
                await until(lambda: good.content == {'a': '1', 'b': '2'})

    run(main)


async def check_awareness(mode, error_type):
    room = YRoom()
    sender = Client('sender')
    good = [Client('good1'), Client('good2')]
    bad = bad_pair(error_type)
    first = awareness_message(1, '{"cursor": 1}')
    second = awareness_message(2, '{"cursor": 2}')
    async with running(room, mode):
        async with serving(room, sender, *good, *bad):
            sender.push(first)
            await until(lambda: all(c.awareness == [first] for c in [sender, *good]))
            await until(lambda: all(c.failed for c in bad))
            await sleep(0.02)
            assert room.awareness.states[42] == {'cursor': 1}
            assert sender in room.clients
            sender.push(second)
            await until(lambda: all(c.awareness == [first, second] for c in [sender, *good]))
            await until(lambda: room.awareness.states[42] == {'cursor': 2})
            sender.push(update_message('a', '1'))
            await until(lambda: all(c.content == {'a': '1'} for c in good))


@pytest.mark.parametrize('mode', MODES)
def test_s2_awareness_run_modes(mode):
    run(lambda: check_awareness(mode, RuntimeError))


@pytest.mark.parametrize('error_type', ERRORS)
def test_s2_awareness_any_exception(error_type):
    run(lambda: check_awareness('context', error_type))


@pytest.mark.parametrize('late', [False, True])
def test_s2_originator_own_delivery_fails(late):
    async def main():
        room = YRoom()
        sender = Client('sender', RuntimeError('boom'), late=late)
        good = Client('good')
        first = awareness_message(1, '{"cursor": 1}')
        second = awareness_message(2, '{"cursor": 2}')
        async with running(room):
            async with serving(room, sender, good):
                sender.push(first)
                await until(lambda: good.awareness == [first] and sender.failed)
                await sleep(0.02)
                assert sender in room.clients
                sender.push(second)
                await until(lambda: good.awareness == [first, second])
                await until(lambda: room.awareness.states[42] == {'cursor': 2})

    run(main)


def test_s2_leave_announcement():
    async def main():
        room = YRoom()
        sender, good = Client('sender'), Client('good')
        bad = bad_pair()
        hello = awareness_message(1, '{"cursor": 1}')
        leave = awareness_message(2, 'null')
        async with running(room):
            async with serving(room, sender, good, *bad):
                sender.push(hello)
                await until(lambda: good.awareness == [hello] and sender.awareness == [hello])
                await sleep(0.02)
                sender.push(leave)
                await until(lambda: good.awareness == [hello, leave])
                await until(lambda: all(c.failed >= 2 for c in bad))
                await sleep(0.02)
                assert 42 not in room.awareness.states
                assert sender.awareness == [hello]
                assert sender in room.clients
                sender.push(update_message('a', '1'))
                await until(lambda: good.content == {'a': '1'})

    run(main)


def test_s3_client_stays_after_failed_update():
    async def main():
        room = YRoom()
        flaky = Client('flaky', RuntimeError('boom'), times=1)
        good = Client('good')
        async with running(room):
            async with serving(room, flaky, good):
                ymap = room.ydoc.get('map', type=Map)
                ymap['a'] = '1'
                await until(lambda: flaky.failed == 1 and good.content == {'a': '1'})
                await sleep(0.02)
                assert flaky in room.clients
                ymap['b'] = '2'
                await until(lambda: good.content == {'a': '1', 'b': '2'})
                last = [m for m in good.messages if is_update(m)][-1]
                await until(lambda: last in flaky.messages)
                flaky.push(update_message('c', '3'))
                await until(lambda: good.content == {'a': '1', 'b': '2', 'c': '3'})
        assert flaky not in room.clients

    run(main)


def test_s3_client_stays_after_failed_awareness():
    async def main():
        room = YRoom()
        flaky = Client('flaky', RuntimeError('boom'), times=1)
        sender = Client('sender')
        first = awareness_message(1, '{"cursor": 1}')
        second = awareness_message(2, '{"cursor": 2}')
        async with running(room):
            async with serving(room, flaky, sender):
                sender.push(first)
                await until(lambda: flaky.failed == 1 and sender.awareness == [first])
                await sleep(0.02)
                assert flaky in room.clients
                sender.push(second)
                await until(lambda: second in flaky.awareness)
        assert flaky not in room.clients

    run(main)


class ListHandler(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records = []

    def emit(self, record):
        self.records.append(record)


@pytest.mark.parametrize('handler_result', [None, True, False])
@pytest.mark.parametrize('kind', ['update', 'awareness'])
def test_s4_reported_on_logger_only(kind, handler_result):
    async def main():
        calls = []
        logger = logging.Logger('room-under-test', logging.DEBUG)
        log_handler = ListHandler()
        logger.addHandler(log_handler)

        def exception_handler(exception, log):
            calls.append(exception)
            return handler_result

        def on_message_error(exception, message, channel):
            calls.append(exception)
            return True

        room = YRoom(
            log=logger,
            exception_handler=None if handler_result is None else exception_handler,
        )
        room.on_message_error = on_message_error
        sender = Client('sender-path')
        bad = [
            Client('first-broken-path', RuntimeError('one')),
            Client('second-broken-path', ValueError('two'), late=True),
        ]

        def reported(client):
            return any(
                record.levelno == logging.ERROR
                and record.exc_info
                and record.exc_info[1] is client.error
                and client.path in record.getMessage()
                for record in log_handler.records
            )

        async with running(room):
            async with serving(room, sender, *bad):
                if kind == 'update':
                    sender.push(update_message('a', '1'))
                else:
                    sender.push(awareness_message(1, '{"cursor": 1}'))
                await until(lambda: all(c.failed for c in bad))
                await until(lambda: all(reported(c) for c in bad))
                await sleep(0.02)
                assert sender in room.clients
        assert calls == []

    run(main)


@pytest.mark.parametrize('handler_result', [None, True, False])
@pytest.mark.parametrize('step', ['initial', 'reply'])
def test_s5_sync_exchange_failure_ends_serve(step, handler_result):
    async def main():
        calls = []

        def exception_handler(exception, log):
            calls.append(exception)
            return handler_result

        room = YRoom(exception_handler=None if handler_result is None else exception_handler)
        client = Client(
            'broken',
            RuntimeError('boom'),
            when=is_step1 if step == 'initial' else is_step2,
        )
        good = Client('good')
        client.push(create_sync_message(Doc()))
        async with running(room):
            async with serving(room, good):
                if handler_result is True:
                    await room.serve(client)
                else:
                    with pytest.raises(Exception):
                        await room.serve(client)
                assert client.failed == 1
                assert client not in room.clients
                assert len(calls) == (0 if handler_result is None else 1)
                assert good in room.clients
                room.ydoc.get('map', type=Map)['a'] = '1'
                await until(lambda: good.content == {'a': '1'})

    run(main)


def test_s6_slow_client_does_not_delay_updates():
    async def main():
        room = YRoom()
        gate = anyio.Event()
        slow, good = Client('slow', gate=gate), Client('good')
        async with running(room):
            async with serving(room, slow, good, *bad_pair()):
                ymap = room.ydoc.get('map', type=Map)
                ymap['a'] = '1'
                await until(lambda: good.content == {'a': '1'})
                ymap['b'] = '2'
                await until(lambda: good.content == {'a': '1', 'b': '2'})
                await sleep(0.02)
                assert slow.content == {}
                gate.set()
                await until(lambda: slow.content == {'a': '1', 'b': '2'})

    run(main)


def test_s6_slow_client_does_not_delay_awareness():
    async def main():
        room = YRoom()
        gate = anyio.Event()
        slow, good, sender = Client('slow', gate=gate), Client('good'), Client('sender')
        first = awareness_message(1, '{"cursor": 1}')
        second = awareness_message(2, '{"cursor": 2}')
        async with running(room):
            async with serving(room, slow, good, sender, *bad_pair()):
                sender.push(first)
                await until(lambda: good.awareness == [first])
                sender.push(second)
                await until(lambda: good.awareness == [first, second])
                await until(lambda: room.awareness.states[42] == {'cursor': 2})
                await sleep(0.02)
                assert slow.awareness == []
                gate.set()
                await until(lambda: first in slow.awareness and second in slow.awareness)
                assert sender in room.clients

    run(main)
