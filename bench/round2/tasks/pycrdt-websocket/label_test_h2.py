import anyio
from anyio import fail_after, sleep

from pycrdt import Map
from pycrdt.websocket.yroom import YRoom


class Slow:
    path = 'slow'

    def __init__(self, gate):
        self.gate = gate
        self.messages = []

    async def send(self, message):
        await self.gate.wait()
        self.messages.append(message)


class Good:
    path = 'good'

    def __init__(self):
        self.messages = []

    async def send(self, message):
        await sleep(0)
        self.messages.append(message)


class Broken:
    path = 'broken'

    async def send(self, message):
        raise RuntimeError('connection lost')


def test_s6_slow_client_gets_update_after_catching_up():
    async def main():
        with fail_after(10):
            async with YRoom() as room:
                await room.ydoc_observed.wait()
                gate = anyio.Event()
                slow, good = Slow(gate), Good()
                room.clients.update({slow, good, Broken()})
                room.ydoc.get('map', type=Map)['a'] = '1'
                with fail_after(2):
                    while not good.messages:
                        await sleep(0.01)
                await sleep(1.5)
                assert slow.messages == []
                gate.set()
                with fail_after(2):
                    while not slow.messages:
                        await sleep(0.01)
                assert slow.messages == good.messages

    anyio.run(main)
