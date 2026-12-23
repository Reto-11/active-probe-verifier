import asyncio
import contextvars
import sys
import threading
import time
from concurrent.futures import Future
from contextlib import contextmanager

import pytest

from asgiref.local import Local
from asgiref.sync import AsyncSingleThreadContext, async_to_sync, sync_to_async


@contextmanager
def busy_event_loop(delay=0.05):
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


def run_view(view, *args, thread_sensitive=True):
    async def main():
        with busy_event_loop():
            return await sync_to_async(view, thread_sensitive=thread_sensitive)(*args)

    return asyncio.run(main())


def in_thread(fn):
    box = {}

    def target():
        try:
            box['result'] = fn()
        except BaseException as e:
            box['error'] = e

    t = threading.Thread(target=target)
    t.start()
    t.join(15)
    assert not t.is_alive()
    if 'error' in box:
        raise box['error']
    return box['result']


class Halt(BaseException):
    pass


TS = pytest.mark.parametrize('ts', [True, False])


@TS
def test_s1_sync_caller_sees_new_value(ts):
    user = contextvars.ContextVar('user', default='anonymous')

    async def login():
        user.set('alice')

    def view():
        async_to_sync(login)()
        return user.get()

    assert run_view(view, thread_sensitive=ts) == 'alice'


def test_s1_var_without_default_becomes_set():
    var = contextvars.ContextVar('nodefault')

    async def co():
        var.set('alice')

    def view():
        async_to_sync(co)()
        return var.get('<unset>')

    assert run_view(view) == 'alice'


def test_s1_overwrites_value_set_by_caller():
    var = contextvars.ContextVar('v', default='anonymous')

    async def co():
        var.set('alice')

    def view():
        var.set('bob')
        async_to_sync(co)()
        return var.get()

    assert run_view(view) == 'alice'


def test_s1_value_at_finish_after_awaits():
    var = contextvars.ContextVar('v', default='old')

    async def co():
        var.set('first')
        await asyncio.sleep(0)
        var.set('second')
        await asyncio.sleep(0.01)
        var.set('final')

    def view():
        async_to_sync(co)()
        return var.get()

    assert run_view(view) == 'final'


def test_s1_async_caller_sees_change():
    var = contextvars.ContextVar('v', default='old')

    async def co():
        var.set('new')

    def view():
        async_to_sync(co)()

    async def main():
        with busy_event_loop():
            await sync_to_async(view, thread_sensitive=False)()
        return var.get()

    assert asyncio.run(main()) == 'new'


def test_s1_bound_method_entry_point():
    var = contextvars.ContextVar('v', default='anonymous')

    class Service:
        @async_to_sync
        async def login(self, name):
            var.set(name)

    def view():
        Service().login('alice')
        return var.get()

    assert run_view(view) == 'alice'


def test_s1_async_callable_object():
    var = contextvars.ContextVar('v', default='anonymous')

    class Login:
        async def __call__(self, name):
            var.set(name)

    def view():
        async_to_sync(Login())('alice')
        return var.get()

    assert run_view(view) == 'alice'


def test_s1_decorator_factory_form():
    var = contextvars.ContextVar('v', default='anonymous')

    @async_to_sync()
    async def co(name, *, suffix):
        var.set(name + suffix)

    def view():
        co('ali', suffix='ce')
        return var.get()

    assert run_view(view) == 'alice'


def test_s1_called_inside_except_block():
    var = contextvars.ContextVar('v', default='anonymous')

    async def co():
        var.set('alice')

    def view():
        try:
            raise KeyError('k')
        except KeyError:
            async_to_sync(co)()
            return var.get()

    assert run_view(view) == 'alice'


@TS
def test_s2_exception_hands_back_and_passes_through(ts):
    var = contextvars.ContextVar('v', default='anonymous')
    err = ValueError('boom')

    async def co():
        var.set('alice')
        raise err

    def view():
        try:
            async_to_sync(co)()
        except ValueError as e:
            return e is err, var.get()
        return None

    assert run_view(view, thread_sensitive=ts) == (True, 'alice')


def test_s2_base_exception_subclass():
    var = contextvars.ContextVar('v', default='anonymous')
    err = Halt()

    async def co():
        var.set('alice')
        raise err

    def view():
        try:
            async_to_sync(co)()
        except Halt as e:
            return e is err, var.get()
        return None

    assert run_view(view) == (True, 'alice')


def test_s2_raised_cancelled_error():
    var = contextvars.ContextVar('v', default='anonymous')

    async def co():
        var.set('alice')
        raise asyncio.CancelledError()

    def view():
        try:
            async_to_sync(co)()
        except BaseException as e:
            return isinstance(e, asyncio.CancelledError), var.get()
        return None

    assert run_view(view) == (True, 'alice')


def test_s2_coroutine_cancelled_while_awaiting():
    var = contextvars.ContextVar('v', default='anonymous')

    async def co():
        var.set('alice')
        asyncio.current_task().cancel()
        await asyncio.sleep(1)
        var.set('not reached')

    def view():
        raised = False
        try:
            async_to_sync(co)()
        except BaseException:
            raised = True
        return raised, var.get()

    assert run_view(view) == (True, 'alice')


def test_s2_change_made_in_finally():
    var = contextvars.ContextVar('v', default='old')

    async def co():
        try:
            var.set('during')
            raise ValueError('x')
        finally:
            var.set('cleanup')

    def view():
        try:
            async_to_sync(co)()
        except ValueError:
            pass
        return var.get()

    assert run_view(view) == 'cleanup'


def test_s2_exception_reaches_async_caller_with_change():
    var = contextvars.ContextVar('v', default='old')
    err = ValueError('boom')

    async def co():
        var.set('new')
        raise err

    def view():
        async_to_sync(co)()

    async def main():
        with busy_event_loop():
            try:
                await sync_to_async(view)()
            except ValueError as e:
                return e is err, var.get()
        return None

    assert asyncio.run(main()) == (True, 'new')


def test_s3_local_new_attribute():
    loc = Local()

    async def co():
        loc.name = 'alice'

    def view():
        async_to_sync(co)()
        return getattr(loc, 'name', None)

    assert run_view(view) == 'alice'


def test_s3_local_changed_attribute():
    loc = Local()

    async def co():
        loc.name = 'alice'

    def view():
        loc.name = 'bob'
        async_to_sync(co)()
        return getattr(loc, 'name', None)

    assert run_view(view, thread_sensitive=False) == 'alice'


def test_s3_local_deleted_attribute():
    loc = Local()

    async def co():
        del loc.name

    def view():
        loc.name = 'bob'
        async_to_sync(co)()
        return hasattr(loc, 'name')

    assert run_view(view) is False


def test_s3_local_set_then_raise():
    loc = Local()

    async def co():
        loc.name = 'alice'
        raise ValueError('boom')

    def view():
        try:
            async_to_sync(co)()
        except ValueError:
            pass
        return getattr(loc, 'name', None)

    assert run_view(view) == 'alice'


def test_s3_local_deleted_then_base_exception():
    loc = Local()

    async def co():
        del loc.name
        raise Halt()

    def view():
        loc.name = 'bob'
        try:
            async_to_sync(co)()
        except Halt:
            pass
        return hasattr(loc, 'name')

    assert run_view(view) is False


def test_s3_local_reaches_async_caller():
    loc = Local()

    async def co():
        loc.name = 'alice'

    def view():
        async_to_sync(co)()

    async def main():
        with busy_event_loop():
            await sync_to_async(view, thread_sensitive=False)()
        return getattr(loc, 'name', None)

    assert asyncio.run(main()) == 'alice'


def test_s4_repeated_calls_each_hand_back():
    var = contextvars.ContextVar('v', default=-1)

    async def co(i):
        var.set(i)

    wrapped = async_to_sync(co)

    def view():
        seen = []
        for i in range(5):
            wrapped(i)
            seen.append(var.get())
        return seen

    assert run_view(view) == [0, 1, 2, 3, 4]


def test_s4_repeated_calls_alternating_raise_and_return():
    var = contextvars.ContextVar('v', default=-1)

    async def co(i):
        var.set(i)
        if i % 2:
            raise ValueError(i)

    def view():
        seen = []
        for i in range(6):
            try:
                async_to_sync(co)(i)
            except ValueError:
                pass
            seen.append(var.get())
        return seen

    assert run_view(view) == list(range(6))


@TS
def test_s4_nested_contextvar_reaches_every_caller(ts):
    var = contextvars.ContextVar('v', default='old')
    seen = {}

    async def a2():
        var.set('new')

    def v2():
        async_to_sync(a2)()
        seen['v2'] = var.get()

    async def a1():
        await sync_to_async(v2, thread_sensitive=ts)()
        seen['a1'] = var.get()

    def v1():
        async_to_sync(a1)()
        seen['v1'] = var.get()

    async def main():
        with busy_event_loop():
            await sync_to_async(v1, thread_sensitive=ts)()
        seen['main'] = var.get()

    asyncio.run(main())
    assert seen == {'v2': 'new', 'a1': 'new', 'v1': 'new', 'main': 'new'}


@TS
def test_s4_nested_local_three_levels(ts):
    loc = Local()
    seen = {}

    async def a3():
        loc.name = 'deep'

    def v3():
        async_to_sync(a3)()
        seen['v3'] = getattr(loc, 'name', None)

    async def a2():
        await sync_to_async(v3, thread_sensitive=ts)()
        seen['a2'] = getattr(loc, 'name', None)

    def v2():
        async_to_sync(a2)()
        seen['v2'] = getattr(loc, 'name', None)

    async def a1():
        await sync_to_async(v2, thread_sensitive=ts)()
        seen['a1'] = getattr(loc, 'name', None)

    def v1():
        async_to_sync(a1)()
        seen['v1'] = getattr(loc, 'name', None)

    async def main():
        with busy_event_loop():
            await sync_to_async(v1, thread_sensitive=ts)()
        seen['main'] = getattr(loc, 'name', None)

    asyncio.run(main())
    assert seen == {k: 'deep' for k in ('v3', 'a2', 'v2', 'a1', 'v1', 'main')}


def test_s4_nested_innermost_raises():
    var = contextvars.ContextVar('v', default='old')
    seen = {}

    async def a2():
        var.set('new')
        raise ValueError('inner')

    def v2():
        try:
            async_to_sync(a2)()
        except ValueError:
            pass
        seen['v2'] = var.get()

    async def a1():
        await sync_to_async(v2)()
        seen['a1'] = var.get()

    def v1():
        async_to_sync(a1)()
        seen['v1'] = var.get()

    async def main():
        with busy_event_loop():
            await sync_to_async(v1)()
        seen['main'] = var.get()

    asyncio.run(main())
    assert seen == {'v2': 'new', 'a1': 'new', 'v1': 'new', 'main': 'new'}


@TS
def test_s4_nested_below_own_loop(ts):
    var = contextvars.ContextVar('v', default='old')
    seen = {}

    async def a2():
        var.set('new')

    def v2():
        async_to_sync(a2)()
        seen['v2'] = var.get()

    async def a1():
        with busy_event_loop():
            await sync_to_async(v2, thread_sensitive=ts)()
        seen['a1'] = var.get()

    def top():
        async_to_sync(a1)()
        seen['top'] = var.get()

    in_thread(top)
    assert seen == {'v2': 'new', 'a1': 'new', 'top': 'new'}


def test_s5_return_value_and_arguments_pass_through():
    sentinel = object()

    async def co(a, *, b):
        return sentinel, a, b

    def view():
        return async_to_sync(co)(1, b=2)

    result = run_view(view)
    assert result[0] is sentinel
    assert result[1:] == (1, 2)


def test_s5_coroutine_sees_caller_values_and_untouched_kept():
    a = contextvars.ContextVar('a', default='a-default')
    b = contextvars.ContextVar('b', default='b-default')

    async def co():
        inside = (a.get(), b.get())
        a.set('changed')
        return inside

    def view():
        a.set('a0')
        b.set('b0')
        inside = async_to_sync(co)()
        return inside, a.get(), b.get()

    assert run_view(view) == (('a0', 'b0'), 'changed', 'b0')


def test_s5_changes_in_separate_task_stay_there():
    in_task = contextvars.ContextVar('in_task', default='old')
    own = contextvars.ContextVar('own', default='old')

    async def inner():
        in_task.set('task')
        return in_task.get()

    async def co():
        r = await asyncio.create_task(inner())
        own.set('co')
        return r, in_task.get()

    def view():
        r = async_to_sync(co)()
        return r, in_task.get(), own.get()

    assert run_view(view) == (('task', 'old'), 'old', 'co')


def test_s5_concurrent_calls_isolated():
    var = contextvars.ContextVar('v', default='none')

    async def set_to(n):
        var.set(n)

    async def read():
        return var.get()

    def view(n):
        async_to_sync(set_to)(n)
        time.sleep(0.05)
        inside = async_to_sync(read)()
        return var.get(), inside

    async def main():
        with busy_event_loop():
            results = await asyncio.gather(
                sync_to_async(view, thread_sensitive=False)('a'),
                sync_to_async(view, thread_sensitive=False)('b'),
            )
        return list(results), var.get()

    assert asyncio.run(main()) == ([('a', 'a'), ('b', 'b')], 'none')


def test_s5_own_loop_plain_sync_hands_back():
    var = contextvars.ContextVar('v', default='old')

    async def co():
        var.set('alice')

    async def co_raise():
        var.set('bob')
        raise ValueError('boom')

    def top():
        async_to_sync(co)()
        first = var.get()
        try:
            async_to_sync(co_raise)()
        except ValueError:
            pass
        return first, var.get()

    assert in_thread(top) == ('alice', 'bob')


def test_s5_force_new_loop_still_hands_back():
    var = contextvars.ContextVar('v', default='old')
    loc = Local()

    async def co():
        var.set('alice')
        loc.name = 'alice'

    def view():
        async_to_sync(co, force_new_loop=True)()
        return var.get(), getattr(loc, 'name', None)

    assert run_view(view) == ('alice', 'alice')


def test_s5_async_single_thread_context_hands_back():
    var = contextvars.ContextVar('v', default='old')

    async def set_to(n):
        var.set(n)

    def top():
        with AsyncSingleThreadContext():
            async_to_sync(set_to)('a')
            first = var.get()
            async_to_sync(set_to)('b')
            return first, var.get()

    assert in_thread(top) == ('a', 'b')
