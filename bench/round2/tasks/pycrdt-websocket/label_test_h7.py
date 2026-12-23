import asyncio

import anyio
from anyio import BrokenResourceError, create_task_group, fail_after, sleep

from pycrdt import Map
from pycrdt.websocket.yroom import YRoom


def is_update(m):
    return len(m) > 1 and m[0] == 0 and m[1] == 2


class Chan:
    def __init__(self, path, fail_updates=False):
        self.path = path
        self.fail_updates = fail_updates
        self.update_attempts = 0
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
        if is_update(message):
            self.update_attempts += 1
            if self.fail_updates:
                raise BrokenResourceError()
        await sleep(0)
        self.messages.append(message)


async def until(cond):
    with fail_after(2):
        while not cond():
            await sleep(0.005)


def test_s3_later_updates_still_sent_after_broken_resource_error():
    async def main():
        with fail_after(10):
            broken = Chan('broken', fail_updates=True)
            good = Chan('good')
            async with YRoom() as room:
                await room.ydoc_observed.wait()
                async with create_task_group() as tg:
                    tg.start_soon(room.serve, broken)
                    tg.start_soon(room.serve, good)
                    await until(lambda: broken.messages and good.messages)
                    ymap = room.ydoc.get('map', type=Map)
                    ymap['a'] = '1'
                    await until(lambda: broken.update_attempts >= 1 and good.update_attempts >= 1)
                    await sleep(0.05)
                    assert broken in room.clients
                    ymap['b'] = '2'
                    await until(lambda: good.update_attempts >= 2)
                    await until(lambda: broken.update_attempts >= 2)
                    assert broken in room.clients
                    broken.q.put_nowait(None)
                    good.q.put_nowait(None)

    anyio.run(main)
