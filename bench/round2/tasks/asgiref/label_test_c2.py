import asyncio
import contextvars
import queue
import sys
import time
from contextlib import contextmanager

from asgiref.sync import async_to_sync, sync_to_async


@contextmanager
def loop_paused_after_wakeups(delay=0.1):
    '''Pause the event loop thread right after it wakes up a waiting thread.

    This stands in for a busy machine, where the woken thread gets to run
    before the event loop thread continues.
    '''
    extra_codes = {queue.Queue.put.__code__, asyncio.BaseEventLoop.create_task.__code__}

    def profiler(frame, event, arg):
        if event != 'return':
            return
        code = frame.f_code
        if code in extra_codes or code.co_filename.endswith('current_thread_executor.py'):
            time.sleep(delay)

    previous = sys.getprofile()
    sys.setprofile(profiler)
    try:
        yield
    finally:
        sys.setprofile(previous)


def test_s1_sync_caller_sees_change_when_loop_paused_after_wakeup():
    user = contextvars.ContextVar('user', default='anonymous')

    async def login(name):
        user.set(name)

    def view(name):
        async_to_sync(login)(name)
        return user.get()

    async def main():
        results = []
        with loop_paused_after_wakeups():
            for name in ('alice', 'bob', 'carol'):
                results.append(await sync_to_async(view)(name))
        return results

    assert asyncio.run(main()) == ['alice', 'bob', 'carol']
