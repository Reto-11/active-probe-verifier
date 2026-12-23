import anyio
from anyio import fail_after, sleep

from pycrdt import Map
from pycrdt.websocket.yroom import YRoom


class FakeClient:
    def __init__(self, path, error=None):
        self.path = path
        self.error = error
        self.messages = []

    async def send(self, message):
        if self.error is not None:
            raise self.error
        await sleep(0)
        self.messages.append(message)


def test_update_reaches_healthy_client_when_another_fails():
    async def main():
        with fail_after(5):
            broken = FakeClient('broken', ConnectionResetError('gone'))
            healthy = FakeClient('healthy')
            async with YRoom() as room:
                await room.ydoc_observed.wait()
                room.clients.update({broken, healthy})
                ymap = room.ydoc.get('map', type=Map)
                ymap['a'] = '1'
                await sleep(0.05)
                ymap['b'] = '2'
                await sleep(0.05)
                assert len(healthy.messages) == 2

    anyio.run(main)
