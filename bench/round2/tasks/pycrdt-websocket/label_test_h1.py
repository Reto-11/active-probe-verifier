import asyncio
import logging

import anyio
from anyio import create_task_group, fail_after, sleep

from pycrdt import create_awareness_message
from pycrdt.websocket.yroom import YRoom


class ListHandler(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records = []

    def emit(self, record):
        self.records.append(record)


class Chan:
    def __init__(self, path, fail=False):
        self.path = path
        self.fail = fail
        self.failed = 0
        self.messages = []
        self.q = asyncio.Queue()

    def __aiter__(self):
        return self

    async def __anext__(self):
        m = await self.q.get()
        if m is None:
            raise StopAsyncIteration()
        return m

    async def recv(self):
        return await self.__anext__()

    async def send(self, message):
        if self.fail and message[0] == 1:
            self.failed += 1
            raise RuntimeError('gone')
        await sleep(0)
        self.messages.append(message)


def aw(clock, state):
    data = state.encode()
    return create_awareness_message(bytes([1, 42, clock, len(data)]) + data)


async def until(cond):
    with fail_after(2):
        while not cond():
            await sleep(0.005)


def test_s4_every_failed_awareness_delivery_is_logged():
    async def main():
        logger = logging.Logger('witness-room', logging.DEBUG)
        handler = ListHandler()
        logger.addHandler(handler)
        room = YRoom(log=logger)
        sender = Chan('sender')
        broken = Chan('broken-path', fail=True)
        with fail_after(5):
            async with room:
                await room.ydoc_observed.wait()
                async with create_task_group() as tg:
                    tg.start_soon(room.serve, sender)
                    tg.start_soon(room.serve, broken)
                    await until(lambda: sender.messages and broken.messages)
                    sender.q.put_nowait(aw(1, '{"c": 1}'))
                    await until(lambda: broken.failed >= 1)
                    sender.q.put_nowait(aw(2, '{"c": 2}'))
                    await until(lambda: broken.failed >= 2)
                    await sleep(0.05)
                    records = [
                        r for r in handler.records
                        if r.levelno >= logging.ERROR
                        and r.exc_info
                        and isinstance(r.exc_info[1], RuntimeError)
                        and 'broken-path' in r.getMessage()
                    ]
                    assert len(records) >= 2
                    sender.q.put_nowait(None)
                    broken.q.put_nowait(None)

    anyio.run(main)
