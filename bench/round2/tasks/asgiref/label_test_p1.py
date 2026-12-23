import asyncio
import contextvars
import sys
import time
from concurrent.futures import Future
from contextlib import contextmanager

from asgiref.sync import async_to_sync, sync_to_async


@contextmanager
def busy_event_loop(delay):
    # Pause the event loop thread each time it has completed a concurrent
    # Future, standing in for a heavily loaded machine.
    codes = (Future.set_result.__code__, Future.set_exception.__code__)

    def profiler(frame, event, arg):
        if event == 'return' and frame.f_code in codes:
            time.sleep(delay)

    previous = sys.getprofile()
    sys.setprofile(profiler)
    try:
        yield
    finally:
        sys.setprofile(previous)


def test_s1_change_kept_after_long_pause():
    user = contextvars.ContextVar('user', default='anonymous')

    async def login():
        user.set('alice')

    def view():
        async_to_sync(login)()
        return user.get()

    async def main():
        with busy_event_loop(1.5):
            return await sync_to_async(view)()

    assert asyncio.run(main()) == 'alice'
