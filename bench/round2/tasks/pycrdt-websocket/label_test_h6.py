import asyncio

import anyio
from anyio import create_task_group, fail_after, sleep

from pycrdt import Doc, Map, create_awareness_message, create_update_message
from pycrdt.websocket.yroom import YRoom


def is_step1(m):
    return len(m) > 1 and m[0] == 0 and m[1] == 0


class Chan:
    def __init__(self, path, gate=None):
        self.path = path
        self.gate = gate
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
        if self.gate is not None and not is_step1(message):
            await self.gate.wait()
        await sleep(0)
        self.messages.append(message)


def update_message(key, value):
    doc = Doc()
    doc.get('map', type=Map)[key] = value
    return create_update_message(doc.get_update())


def awareness_message(clock, state):
    data = state.encode()
    return create_awareness_message(bytes([1, 42, clock, len(data)]) + data)


async def until(cond):
    with fail_after(2):
        while not cond():
            await sleep(0.005)


def test_s6_slow_originator_does_not_hold_up_its_further_messages():
    async def main():
        with fail_after(10):
            gate = anyio.Event()
            sender = Chan('slow-sender', gate)
            peer = Chan('peer')
            hello = awareness_message(1, '{"cursor": 1}')
            async with YRoom() as room:
                await room.ydoc_observed.wait()
                async with create_task_group() as tg:
                    tg.start_soon(room.serve, sender)
                    tg.start_soon(room.serve, peer)
                    await until(lambda: sender.messages and peer.messages)
                    sender.q.put_nowait(hello)
                    sender.q.put_nowait(update_message('a', '1'))
                    await until(lambda: hello in peer.messages)
                    await until(lambda: (room.ydoc.get('map', type=Map).to_py() or {}) == {'a': '1'})
                    gate.set()
                    await until(lambda: hello in sender.messages)
                    sender.q.put_nowait(None)
                    peer.q.put_nowait(None)

    anyio.run(main)
