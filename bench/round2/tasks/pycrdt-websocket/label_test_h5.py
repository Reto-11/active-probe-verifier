import logging

import anyio
from anyio import BrokenResourceError, fail_after, sleep

from pycrdt import Map
from pycrdt.websocket.yroom import YRoom


class ListHandler(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records = []

    def emit(self, record):
        self.records.append(record)


class Broken:
    path = 'broken-stream-client'

    def __init__(self):
        self.errors = []

    async def send(self, message):
        error = BrokenResourceError()
        self.errors.append(error)
        raise error


class Good:
    path = 'good-client'

    def __init__(self):
        self.messages = []

    async def send(self, message):
        await sleep(0)
        self.messages.append(message)


def test_s4_broken_resource_error_logged_as_error():
    async def main():
        logger = logging.Logger('witness-room', logging.DEBUG)
        handler = ListHandler()
        logger.addHandler(handler)
        broken, good = Broken(), Good()
        with fail_after(5):
            async with YRoom(log=logger) as room:
                await room.ydoc_observed.wait()
                room.clients.update({broken, good})
                room.ydoc.get('map', type=Map)['a'] = '1'
                while not (good.messages and broken.errors):
                    await sleep(0.005)
                await sleep(0.05)
                assert any(
                    r.levelno >= logging.ERROR
                    and r.exc_info
                    and any(r.exc_info[1] is e for e in broken.errors)
                    and broken.path in r.getMessage()
                    for r in handler.records
                )

    anyio.run(main)
