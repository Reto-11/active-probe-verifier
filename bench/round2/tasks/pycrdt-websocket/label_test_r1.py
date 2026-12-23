import anyio
from anyio import Event, create_task_group, fail_after, sleep, sleep_forever

from pycrdt import Awareness, Doc, create_awareness_message, create_sync_message
from pycrdt.websocket.yroom import YRoom


class SlowClient:
    path = 'slow'

    def __init__(self):
        self.gate = Event()
        self.messages = []

    async def send(self, message):
        await self.gate.wait()
        self.messages.append(message)


class Originator:
    path = 'originator'

    def __init__(self, incoming):
        self.incoming = incoming
        self.sent = 0

    async def send(self, message):
        self.sent += 1
        # the initial sync message succeeds, everything afterwards fails
        if self.sent > 1:
            raise ConnectionResetError('gone')

    async def __aiter__(self):
        for message in self.incoming:
            yield message
            await sleep(0.05)
        await sleep_forever()


def test_s6_slow_client_gets_awareness_after_originator_sync_reply_fails():
    async def main():
        with fail_after(5):
            remote = Awareness(Doc())
            remote.set_local_state({'user': 'x'})
            awareness_message = create_awareness_message(
                remote.encode_awareness_update([remote.client_id])
            )
            sync_request = create_sync_message(Doc())
            slow = SlowClient()
            originator = Originator([awareness_message, sync_request])
            async with YRoom(exception_handler=lambda exc, log: True) as room:
                await room.ydoc_observed.wait()
                room.clients.add(slow)
                async with create_task_group() as tg:
                    tg.start_soon(room.serve, originator)
                    # the awareness message is relayed, then the sync reply fails
                    await sleep(0.3)
                    # the slow client catches up
                    slow.gate.set()
                    await sleep(0.1)
                    received = list(slow.messages)
                    tg.cancel_scope.cancel()
            assert awareness_message in received

    anyio.run(main)
