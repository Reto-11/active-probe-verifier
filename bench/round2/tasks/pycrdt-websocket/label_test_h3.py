import math

import anyio
from anyio import create_memory_object_stream, create_task_group, fail_after, sleep

from pycrdt import Map
from pycrdt.websocket.yroom import YRoom


class Chan:
    def __init__(self, path, fail_updates=False):
        self.path = path
        self.fail_updates = fail_updates
        self.failed = 0
        self.messages = []
        self._in_send, self._in_recv = create_memory_object_stream(math.inf)

    def __aiter__(self):
        return self

    async def __anext__(self):
        try:
            return await self._in_recv.receive()
        except (anyio.EndOfStream, anyio.ClosedResourceError):
            raise StopAsyncIteration

    async def recv(self):
        return await self.__anext__()

    async def send(self, message):
        message = bytes(message)
        if self.fail_updates and len(message) > 1 and message[0] == 0 and message[1] == 2:
            self.failed += 1
            raise RuntimeError('connection lost')
        await sleep(0)
        self.messages.append(message)

    def close(self):
        self._in_send.close()


def test_s3_client_stays_after_many_failed_deliveries():
    async def main():
        with fail_after(10):
            broken = Chan('broken', fail_updates=True)
            good = Chan('good')
            async with YRoom() as room:
                await room.ydoc_observed.wait()
                async with create_task_group() as tg:
                    tg.start_soon(room.serve, broken)
                    tg.start_soon(room.serve, good)
                    while not (broken.messages and good.messages):
                        await sleep(0.005)
                    ymap = room.ydoc.get('map', type=Map)
                    for i in range(15):
                        ymap['k%d' % i] = str(i)
                        await sleep(0.01)
                    with fail_after(3):
                        while broken.failed < 15:
                            await sleep(0.005)
                    await sleep(0.05)
                    assert broken in room.clients
                    broken.close()
                    good.close()

    anyio.run(main)
