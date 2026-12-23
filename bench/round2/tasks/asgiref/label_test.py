import asyncio
import contextvars
import sys
import time
from concurrent.futures import Future
from contextlib import contextmanager

import pytest

from asgiref.local import Local
from asgiref.sync import AsyncSingleThreadContext, async_to_sync, sync_to_async


class CustomBaseException(BaseException):
    pass


@contextmanager
def busy_event_loop(delay=0.05):
    '''Pause this thread each time it has completed a concurrent Future.

    This stands in for a busy machine, where another thread gets to run at
    that moment. It never changes what the code does, only its timing.
    '''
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


def run_sync_under_loop(func, thread_sensitive=True):
    async def main():
        with busy_event_loop():
            return await sync_to_async(func, thread_sensitive=thread_sensitive)()

    return asyncio.run(main())


def new_var():
    return contextvars.ContextVar('label_var', default='default')


# -- s1: the coroutine returns --


@pytest.mark.parametrize('awaits', [False, True])
@pytest.mark.parametrize('preset', [False, True])
def test_s1_change_visible_after_return(awaits, preset):
    var = new_var()

    async def change():
        var.set('first')
        if awaits:
            await asyncio.sleep(0)
        var.set('last')

    def work():
        if preset:
            var.set('caller')
        async_to_sync(change)()
        return var.get()

    assert run_sync_under_loop(work) == 'last'


def test_s1_variable_without_default_and_several_variables():
    one = contextvars.ContextVar('one')
    two = contextvars.ContextVar('two')

    async def change():
        one.set(1)
        two.set([2])

    def work():
        async_to_sync(change)()
        return one.get(None), two.get(None)

    assert run_sync_under_loop(work) == (1, [2])


def test_s1_called_while_handling_an_exception():
    var = new_var()

    async def change():
        var.set('changed')

    def work():
        try:
            raise KeyError('being handled')
        except KeyError:
            async_to_sync(change)()
            return var.get()

    assert run_sync_under_loop(work) == 'changed'


def test_s1_decorated_method():
    var = new_var()

    class Service:
        @async_to_sync
        async def change(self, value):
            var.set(value)

    def work():
        Service().change('method')
        return var.get()

    assert run_sync_under_loop(work) == 'method'


def test_s1_outermost_caller_is_sync():
    var = new_var()
    seen = []

    async def change():
        var.set('changed')

    def work():
        async_to_sync(change)()
        seen.append(var.get())

    async def outer():
        with busy_event_loop():
            await sync_to_async(work)()

    async_to_sync(outer)()
    assert seen == ['changed']


def test_s1_many_calls_with_frequent_thread_switches():
    var = new_var()

    async def change(value):
        var.set(value)

    def work():
        lost = 0
        for number in range(300):
            async_to_sync(change)(number)
            if var.get() != number:
                lost += 1
        return lost

    async def main():
        return await sync_to_async(work)()

    interval = sys.getswitchinterval()
    sys.setswitchinterval(1e-5)
    try:
        assert asyncio.run(main()) == 0
    finally:
        sys.setswitchinterval(interval)


# -- s2: the coroutine raises --


@pytest.mark.parametrize(
    'exc_type',
    [ValueError, CustomBaseException, SystemExit, asyncio.CancelledError],
)
def test_s2_change_visible_after_exception(exc_type):
    var = new_var()

    async def change():
        var.set('changed')
        await asyncio.sleep(0)
        raise exc_type('stop')

    def work():
        try:
            async_to_sync(change)()
        except exc_type:
            return 'raised', var.get()
        return 'returned', var.get()

    assert run_sync_under_loop(work) == ('raised', 'changed')


def test_s2_change_made_while_unwinding():
    var = new_var()

    async def change():
        try:
            var.set('body')
            raise ValueError('stop')
        finally:
            var.set('cleanup')

    def work():
        with pytest.raises(ValueError):
            async_to_sync(change)()
        return var.get()

    assert run_sync_under_loop(work) == 'cleanup'


def test_s2_exception_while_handling_another():
    var = new_var()

    async def change():
        var.set('changed')
        raise ValueError('second')

    def work():
        try:
            raise KeyError('first')
        except KeyError:
            try:
                async_to_sync(change)()
            except ValueError:
                return var.get()

    assert run_sync_under_loop(work) == 'changed'


def test_s2_running_coroutine_is_cancelled_from_outside():
    var = new_var()
    seen = []

    async def main():
        started = asyncio.Event()

        async def change():
            var.set('started')
            started.set()
            try:
                await asyncio.sleep(10)
            finally:
                var.set('cancelled')

        def work():
            try:
                async_to_sync(change)()
            except asyncio.CancelledError:
                seen.append(var.get())

        with busy_event_loop():
            task = asyncio.ensure_future(sync_to_async(work)())
            await started.wait()
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    asyncio.run(main())
    assert seen == ['cancelled']


# -- s3: Local --


@pytest.mark.parametrize('fail', [False, True])
@pytest.mark.parametrize('action', ['set', 'change', 'delete'])
def test_s3_local_attributes(action, fail):
    local = Local()

    async def change():
        if action == 'delete':
            del local.value
        else:
            local.value = 'new'
        if fail:
            raise ValueError('stop')

    def work():
        if action != 'set':
            local.value = 'old'
        try:
            async_to_sync(change)()
        except ValueError:
            pass
        return getattr(local, 'value', 'missing')

    expected = 'missing' if action == 'delete' else 'new'
    assert run_sync_under_loop(work) == expected


# -- s4: repeated and nested calls --


@pytest.mark.parametrize('thread_sensitive', [True, False])
def test_s4_repeated_calls(thread_sensitive):
    var = contextvars.ContextVar('counter', default=0)

    async def increment():
        var.set(var.get() + 1)

    def work():
        seen = []
        for _ in range(4):
            async_to_sync(increment)()
            seen.append(var.get())
        return seen

    assert run_sync_under_loop(work, thread_sensitive) == [1, 2, 3, 4]


@pytest.mark.parametrize('fail', [False, True])
@pytest.mark.parametrize('thread_sensitive', [True, False])
def test_s4_nested_change_reaches_every_level(thread_sensitive, fail):
    var = new_var()
    local = Local()
    seen = []

    def record(level):
        seen.append((level, var.get(), getattr(local, 'value', None)))

    async def innermost():
        var.set('deep')
        local.value = 'deep'
        if fail:
            raise ValueError('stop')

    def inner_sync():
        try:
            async_to_sync(innermost)()
        finally:
            record('inner sync')

    async def middle():
        try:
            await sync_to_async(inner_sync, thread_sensitive=thread_sensitive)()
        finally:
            record('middle async')

    def outer_sync():
        try:
            async_to_sync(middle)()
        finally:
            record('outer sync')

    async def main():
        with busy_event_loop():
            try:
                await sync_to_async(outer_sync, thread_sensitive=thread_sensitive)()
            except ValueError:
                pass
        record('outer async')

    asyncio.run(main())
    levels = ['inner sync', 'middle async', 'outer sync', 'outer async']
    assert seen == [(level, 'deep', 'deep') for level in levels]


# -- s5: what stays as it is --


def test_s5_return_value_is_passed_through():
    result = object()

    async def give():
        return result

    assert run_sync_under_loop(lambda: async_to_sync(give)()) is result


def test_s5_exception_is_passed_through():
    error = ValueError('mine')

    async def fail():
        raise error

    def work():
        with pytest.raises(ValueError) as caught:
            async_to_sync(fail)()
        return caught.value

    assert run_sync_under_loop(work) is error


def test_s5_caller_values_visible_and_untouched_values_kept():
    var = new_var()
    other = new_var()
    local = Local()

    async def look():
        other.set('changed')
        return var.get(), local.value

    def work():
        var.set('caller')
        local.value = 'caller local'
        inside = async_to_sync(look)()
        return inside, (var.get(), local.value)

    expected = ('caller', 'caller local')
    assert run_sync_under_loop(work) == (expected, expected)


def test_s5_changes_in_a_separate_task_stay_there():
    var = new_var()

    async def child():
        var.set('child')

    async def parent():
        await asyncio.create_task(child())

    def work():
        var.set('caller')
        async_to_sync(parent)()
        return var.get()

    assert run_sync_under_loop(work) == 'caller'


def test_s5_concurrent_calls_are_isolated():
    var = new_var()

    async def change(value):
        var.set(value)
        await asyncio.sleep(0.01)

    def work(value):
        async_to_sync(change)(value)
        return var.get()

    async def main():
        call = sync_to_async(work, thread_sensitive=False)
        with busy_event_loop(0.02):
            results = await asyncio.gather(*(call(n) for n in range(4)))
        return results, var.get()

    assert asyncio.run(main()) == ([0, 1, 2, 3], 'default')


@pytest.mark.parametrize('fail', [False, True])
@pytest.mark.parametrize('mode', ['plain', 'single_thread', 'force_new_loop'])
def test_s5_own_event_loop_still_hands_changes_back(mode, fail):
    var = new_var()
    local = Local()

    async def change():
        var.set('changed')
        local.value = 'changed'
        if fail:
            raise ValueError('stop')

    def work():
        call = async_to_sync(change, force_new_loop=mode == 'force_new_loop')
        try:
            call()
        except ValueError:
            pass
        return var.get(), getattr(local, 'value', None)

    if mode == 'plain':
        result = work()
    elif mode == 'single_thread':
        with AsyncSingleThreadContext():
            result = work()
    else:
        result = run_sync_under_loop(work)
    assert result == ('changed', 'changed')
