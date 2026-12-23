import asyncio
import contextvars
import sys
import threading
import time
from concurrent.futures import Future
from contextlib import contextmanager, nullcontext

import pytest

from asgiref.local import Local
from asgiref.sync import async_to_sync, sync_to_async


@contextmanager
def busy_event_loop(delay=0.05):
    """Pause this thread each time it has completed a concurrent Future."""
    codes = (Future.set_result.__code__, Future.set_exception.__code__)

    def profiler(frame, event, arg):
        if event == "return" and frame.f_code in codes:
            time.sleep(delay)

    previous = sys.getprofile()
    sys.setprofile(profiler)
    try:
        yield
    finally:
        sys.setprofile(previous)


@pytest.fixture(params=[False, True], ids=["plain", "busy"])
def busy(request):
    return request.param


def run(main, busy, delay=0.03):
    async def wrapper():
        cm = busy_event_loop(delay) if busy else nullcontext()
        with cm:
            return await main()

    return asyncio.run(wrapper())


def make_var(default="anonymous"):
    return contextvars.ContextVar("v", default=default)


class MyBase(BaseException):
    pass


# ---------------------------------------------------------------- reported case


def test_sync_caller_sees_change(busy):
    user = make_var()

    async def login():
        user.set("alice")

    def view():
        async_to_sync(login)()
        return user.get()

    async def main():
        return await sync_to_async(view)()

    assert run(main, busy) == "alice"


def test_async_caller_sees_change(busy):
    user = make_var()

    async def login():
        user.set("alice")

    def view():
        async_to_sync(login)()

    async def main():
        await sync_to_async(view)()
        return user.get()

    assert run(main, busy) == "alice"


@pytest.mark.parametrize("ts", [True, False])
def test_both_callers_thread_sensitivity(busy, ts):
    user = make_var()

    async def login():
        user.set("alice")

    def view():
        async_to_sync(login)()
        return user.get()

    async def main():
        inner = await sync_to_async(view, thread_sensitive=ts)()
        return inner, user.get()

    assert run(main, busy) == ("alice", "alice")


def test_repeated_calls_in_one_sync_function(busy):
    counter = make_var(0)

    async def bump():
        counter.set(counter.get() + 1)

    def view():
        seen = []
        for _ in range(15):
            async_to_sync(bump)()
            seen.append(counter.get())
        return seen

    async def main():
        seen = await sync_to_async(view)()
        return seen, counter.get()

    seen, final = run(main, busy, delay=0.01)
    assert seen == list(range(1, 16))
    assert final == 15


def test_repeated_runs_never_lose_change():
    user = make_var()

    async def login(i):
        user.set(i)

    def view(i):
        async_to_sync(login)(i)
        return user.get()

    async def main():
        out = []
        for i in range(10):
            out.append(await sync_to_async(view)(i))
        return out

    assert run(main, True, delay=0.01) == list(range(10))


def test_multiple_vars_set_in_one_call(busy):
    a, b, c = make_var(), make_var(), make_var()

    async def co():
        a.set(1)
        b.set(2)
        c.set(3)
        a.set(10)

    def view():
        async_to_sync(co)()
        return a.get(), b.get(), c.get()

    async def main():
        return await sync_to_async(view)()

    assert run(main, busy) == (10, 2, 3)


def test_change_after_await_point(busy):
    user = make_var()

    async def co():
        await asyncio.sleep(0.01)
        user.set("late")
        await asyncio.sleep(0.01)
        user.set("later")

    def view():
        async_to_sync(co)()
        return user.get()

    async def main():
        return await sync_to_async(view)()

    assert run(main, busy) == "later"


def test_many_vars(busy):
    vs = [contextvars.ContextVar(f"v{i}", default=-1) for i in range(150)]

    async def co():
        for i, v in enumerate(vs):
            v.set(i)

    def view():
        async_to_sync(co)()
        return [v.get() for v in vs]

    async def main():
        res = await sync_to_async(view)()
        return res, [v.get() for v in vs]

    res, after = run(main, busy)
    assert res == list(range(150))
    assert after == list(range(150))


def test_reset_token_restores_original(busy):
    user = make_var()

    async def co():
        tok = user.set("tmp")
        user.reset(tok)

    def view():
        user.set("orig")
        async_to_sync(co)()
        return user.get()

    async def main():
        return await sync_to_async(view)()

    assert run(main, busy) == "orig"


# ---------------------------------------------------------------- exceptions


@pytest.mark.parametrize(
    "exc",
    [
        ValueError("boom"),
        RuntimeError("x"),
        KeyError("k"),
        MyBase("base"),
        asyncio.CancelledError(),
        asyncio.TimeoutError(),
        StopIteration(),
    ],
    ids=lambda e: type(e).__name__,
)
def test_exception_hands_back_changes(busy, exc):
    user = make_var()

    async def co():
        user.set("alice")
        raise exc

    def view():
        caught = None
        try:
            async_to_sync(co)()
        except BaseException as e:  # noqa: BLE001
            caught = e
        return caught, user.get()

    async def main():
        caught, inner = await sync_to_async(view)()
        return caught, inner, user.get()

    caught, inner, outer = run(main, busy)
    assert caught is exc
    assert inner == "alice"
    assert outer == "alice"


def test_cancelled_inner_task_hands_back_changes(busy):
    user = make_var()

    async def co():
        user.set("alice")
        t = asyncio.ensure_future(asyncio.sleep(10))
        await asyncio.sleep(0)
        t.cancel()
        await t

    def view():
        try:
            async_to_sync(co)()
        except asyncio.CancelledError:
            cancelled = True
        else:
            cancelled = False
        return cancelled, user.get()

    async def main():
        res = await sync_to_async(view)()
        return res, user.get()

    (cancelled, inner), outer = run(main, busy)
    assert cancelled
    assert inner == "alice"
    assert outer == "alice"


def test_exception_after_await_hands_back_changes(busy):
    user = make_var()

    async def co():
        user.set("a")
        await asyncio.sleep(0.01)
        user.set("b")
        raise ValueError("late")

    def view():
        with pytest.raises(ValueError, match="late"):
            async_to_sync(co)()
        return user.get()

    async def main():
        return await sync_to_async(view)(), user.get()

    assert run(main, busy) == ("b", "b")


def test_change_in_finally_during_exception(busy):
    user = make_var()

    async def co():
        try:
            user.set("try")
            raise KeyError("x")
        finally:
            user.set("finally")

    def view():
        with pytest.raises(KeyError):
            async_to_sync(co)()
        return user.get()

    async def main():
        return await sync_to_async(view)()

    assert run(main, busy) == "finally"


def test_exception_propagates_unchanged_without_change(busy):
    class Err(Exception):
        pass

    err = Err("same")

    async def co():
        raise err

    def view():
        try:
            async_to_sync(co)()
        except Err as e:
            return e

    async def main():
        return await sync_to_async(view)()

    assert run(main, busy) is err


# ---------------------------------------------------------------- nesting


@pytest.mark.parametrize("ts", [True, False])
def test_nested_innermost_change_reaches_all(busy, ts):
    user = make_var()

    async def innermost():
        user.set("deep")

    def inner_sync():
        async_to_sync(innermost)()
        return user.get()

    async def mid():
        seen_inner = await sync_to_async(inner_sync, thread_sensitive=ts)()
        return seen_inner, user.get()

    def view():
        res = async_to_sync(mid)()
        return res, user.get()

    async def main():
        res = await sync_to_async(view, thread_sensitive=ts)()
        return res, user.get()

    ((inner_seen, mid_seen), view_seen), main_seen = run(main, busy)
    assert inner_seen == "deep"
    assert mid_seen == "deep"
    assert view_seen == "deep"
    assert main_seen == "deep"


@pytest.mark.parametrize("ts", [True, False])
def test_nested_each_level_sets_value(busy, ts):
    log = make_var("")

    async def innermost():
        log.set(log.get() + "c")

    def inner_sync():
        log.set(log.get() + "b")
        async_to_sync(innermost)()
        log.set(log.get() + "d")

    async def mid():
        log.set(log.get() + "a")
        await sync_to_async(inner_sync, thread_sensitive=ts)()
        log.set(log.get() + "e")

    def view():
        async_to_sync(mid)()
        return log.get()

    async def main():
        res = await sync_to_async(view, thread_sensitive=ts)()
        return res, log.get()

    assert run(main, busy) == ("abcde", "abcde")


def test_nested_exception_at_innermost(busy):
    user = make_var()

    async def innermost():
        user.set("deep")
        raise ValueError("inner")

    def inner_sync():
        try:
            async_to_sync(innermost)()
        except ValueError:
            pass
        return user.get()

    async def mid():
        return await sync_to_async(inner_sync)()

    def view():
        return async_to_sync(mid)(), user.get()

    async def main():
        return await sync_to_async(view)(), user.get()

    assert run(main, busy) == (("deep", "deep"), "deep")


def test_async_to_sync_calling_async_to_sync_via_sync_function(busy):
    user = make_var()

    async def leaf():
        user.set(user.get() + "!")

    def helper():
        async_to_sync(leaf)()
        async_to_sync(leaf)()

    async def mid():
        await sync_to_async(helper)()
        return user.get()

    def view():
        return async_to_sync(mid)(), user.get()

    async def main():
        return await sync_to_async(view)()

    assert run(main, busy) == ("anonymous!!", "anonymous!!")


# ---------------------------------------------------------------- Local


def test_local_set_visible_to_sync_and_async_callers(busy):
    loc = Local()

    async def co():
        loc.value = 5

    def view():
        async_to_sync(co)()
        return loc.value

    async def main():
        inner = await sync_to_async(view)()
        return inner, loc.value

    assert run(main, busy) == (5, 5)


def test_local_change_visible(busy):
    loc = Local()

    async def co():
        loc.value = loc.value + 1

    def view():
        loc.value = 1
        async_to_sync(co)()
        return loc.value

    async def main():
        return await sync_to_async(view)(), loc.value

    assert run(main, busy) == (2, 2)


def test_local_delete_visible(busy):
    loc = Local()

    async def co():
        del loc.value

    def view():
        loc.value = 1
        async_to_sync(co)()
        return hasattr(loc, "value")

    async def main():
        return await sync_to_async(view)(), hasattr(loc, "value")

    assert run(main, busy) == (False, False)


def test_local_delete_in_async_caller_visible(busy):
    loc = Local()

    async def co():
        del loc.value

    def view():
        async_to_sync(co)()

    async def main():
        loc.value = "there"
        await sync_to_async(view)()
        return hasattr(loc, "value")

    assert run(main, busy) is False


def test_local_set_then_exception(busy):
    loc = Local()

    async def co():
        loc.value = "set"
        raise RuntimeError("x")

    def view():
        with pytest.raises(RuntimeError):
            async_to_sync(co)()
        return loc.value

    async def main():
        return await sync_to_async(view)(), loc.value

    assert run(main, busy) == ("set", "set")


@pytest.mark.parametrize("ts", [True, False])
def test_local_nested(busy, ts):
    loc = Local()

    async def innermost():
        loc.value = "deep"

    def inner_sync():
        async_to_sync(innermost)()

    async def mid():
        await sync_to_async(inner_sync, thread_sensitive=ts)()
        return loc.value

    def view():
        return async_to_sync(mid)(), loc.value

    async def main():
        res = await sync_to_async(view, thread_sensitive=ts)()
        return res, loc.value

    assert run(main, busy) == (("deep", "deep"), "deep")


# ---------------------------------------------------------------- unchanged behaviour


def test_return_value_and_args(busy):
    async def co(a, b=0, *, c=0):
        return a + b + c

    def view():
        return async_to_sync(co)(1, 2, c=3)

    async def main():
        return await sync_to_async(view)()

    assert run(main, busy) == 6


def test_coroutine_sees_callers_values(busy):
    user = make_var()

    async def co():
        return user.get()

    def view():
        user.set("from-sync")
        return async_to_sync(co)()

    async def main():
        user.set("from-main")
        a = await sync_to_async(lambda: async_to_sync(co)())()
        b = await sync_to_async(view)()
        return a, b

    assert run(main, busy) == ("from-main", "from-sync")


def test_untouched_values_left_alone(busy):
    a, b = make_var(), make_var()

    async def co():
        a.set("changed")

    def view():
        b.set("keep")
        async_to_sync(co)()
        return a.get(), b.get()

    async def main():
        b.set("main-b")
        res = await sync_to_async(view)()
        return res, b.get()

    res, main_b = run(main, busy)
    assert res == ("changed", "keep")
    assert main_b == "keep"


def test_no_change_means_no_change(busy):
    user = make_var()

    async def co():
        return user.get()

    def view():
        user.set("mine")
        async_to_sync(co)()
        return user.get()

    async def main():
        user.set("main")
        res = await sync_to_async(view)()
        return res

    assert run(main, busy) == "mine"


def test_changes_in_separate_task_stay_in_task(busy):
    user = make_var()
    other = make_var()

    async def child():
        user.set("child")
        other.set("child-other")

    async def co():
        user.set("parent")
        await asyncio.ensure_future(child())
        return user.get()

    def view():
        res = async_to_sync(co)()
        return res, user.get(), other.get()

    async def main():
        return await sync_to_async(view)()

    assert run(main, busy) == ("parent", "parent", "anonymous")


def test_only_child_task_changes_do_not_leak(busy):
    user = make_var()

    async def child():
        user.set("child")

    async def co():
        await asyncio.gather(child(), child())

    def view():
        async_to_sync(co)()
        return user.get()

    async def main():
        return await sync_to_async(view)(), user.get()

    assert run(main, busy) == ("anonymous", "anonymous")


def test_concurrent_calls_do_not_see_each_other(busy):
    user = make_var()

    async def co(name, delay):
        assert user.get() == name
        user.set(name + "-done")
        await asyncio.sleep(delay)
        return user.get()

    def view(name, delay):
        user.set(name)
        r = async_to_sync(co)(name, delay)
        return r, user.get()

    async def one(name, delay):
        user.set(name)
        res = await sync_to_async(view, thread_sensitive=False)(name, delay)
        return res, user.get()

    async def main():
        return await asyncio.gather(
            *[one(f"n{i}", 0.01 * (5 - i)) for i in range(5)]
        )

    out = run(main, busy, delay=0.01)
    for i, (res, outer) in enumerate(out):
        assert res == (f"n{i}-done", f"n{i}-done")
        assert outer == f"n{i}-done"


def test_concurrent_threads_isolated():
    user = make_var()
    results = {}

    async def co(name):
        assert user.get() == name
        await asyncio.sleep(0.01)
        user.set(name + "!")

    def worker(name):
        user.set(name)
        async_to_sync(co)(name)
        results[name] = user.get()

    threads = [threading.Thread(target=worker, args=(f"t{i}",)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results == {f"t{i}": f"t{i}!" for i in range(6)}


# ---------------------------------------------------------------- own-loop calls


def test_plain_sync_call_without_outer_loop():
    user = make_var()

    async def co():
        user.set("alice")
        return 1

    assert async_to_sync(co)() == 1
    assert user.get() == "alice"


def test_plain_sync_call_exception_hands_back():
    user = make_var()

    async def co():
        user.set("alice")
        raise ValueError("x")

    with pytest.raises(ValueError):
        async_to_sync(co)()
    assert user.get() == "alice"


def test_plain_sync_repeated_calls():
    counter = make_var(0)

    async def bump():
        counter.set(counter.get() + 1)

    for _ in range(10):
        async_to_sync(bump)()
    assert counter.get() == 10


def test_plain_sync_local():
    loc = Local()

    async def co():
        loc.value = 3

    async_to_sync(co)()
    assert loc.value == 3


def test_plain_sync_with_sync_to_async_inside():
    user = make_var()

    def leaf():
        async_to_sync(inner)()
        return user.get()

    async def inner():
        user.set("deep")

    async def co():
        r = await sync_to_async(leaf)()
        return r, user.get()

    assert async_to_sync(co)() == ("deep", "deep")
    assert user.get() == "deep"


def test_calling_from_running_loop_still_errors():
    async def co():
        return 1

    async def main():
        with pytest.raises(RuntimeError):
            async_to_sync(co)()

    asyncio.run(main())
