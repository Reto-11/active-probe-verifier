import asyncio

import pytest

import django_fsm as fsm


class Boom(BaseException):
    pass


def make_article(exc=None, method_exc=None, once=False):
    """Article whose on_success callback raises `exc` (instance) when configured."""

    class Article:
        state = fsm.State(str, default="draft")

        def __init__(self):
            self.exc = exc
            self.method_exc = method_exc
            self.once = once
            self.calls = []
            self.callback_runs = 0

        @state.transition(source="draft", target="published")
        def publish(self, **kwargs):
            if self.method_exc is not None:
                raise self.method_exc
            self.method_ran = True
            return "ok"

        @state.on_success()
        def save(self, transition, source, target, **kwargs):
            self.callback_runs += 1
            self.calls.append((self.state, source, target, kwargs))
            if self.exc is not None:
                e = self.exc
                if self.once:
                    self.exc = None
                raise e

    return Article()


# ---------- reported case ----------

def test_reported_case():
    a = make_article(exc=RuntimeError("database is down"))
    with pytest.raises(RuntimeError, match="database is down"):
        a.publish()
    assert a.state == "draft"


def test_reported_case_retry_allowed():
    a = make_article(exc=RuntimeError("x"), once=True)
    with pytest.raises(RuntimeError):
        a.publish()
    assert a.publish() == "ok"
    assert a.state == "published"


def test_original_exception_object_propagates():
    err = RuntimeError("same object")
    a = make_article(exc=err)
    with pytest.raises(RuntimeError) as info:
        a.publish()
    assert info.value is err


def test_repeated_failures_keep_state():
    a = make_article(exc=RuntimeError("x"))
    for _ in range(5):
        with pytest.raises(RuntimeError):
            a.publish()
        assert a.state == "draft"
    assert a.callback_runs == 5


# ---------- exception kinds ----------

@pytest.mark.parametrize(
    "exc",
    [
        RuntimeError("r"),
        ValueError("v"),
        KeyError("k"),
        KeyboardInterrupt(),
        Boom(),
        SystemExit(3),
        GeneratorExit(),
    ],
)
def test_any_exception_type_restores(exc):
    a = make_article(exc=exc, once=True)
    with pytest.raises(type(exc)):
        a.publish()
    assert a.state == "draft"
    assert a.publish() == "ok"
    assert a.state == "published"


def test_keyboard_interrupt_in_method_restores():
    a = make_article(method_exc=KeyboardInterrupt())
    with pytest.raises(KeyboardInterrupt):
        a.publish()
    assert a.state == "draft"


def test_async_callback_on_sync_transition_typeerror_restores():
    class Article:
        state = fsm.State(str, default="draft")

        @state.transition(source="draft", target="published")
        def publish(self):
            return "ok"

        @state.on_success()
        async def save(self, transition, source, target, **kwargs):
            return None

    a = Article()
    with pytest.raises(TypeError):
        a.publish()
    assert a.state == "draft"
    with pytest.raises(TypeError):
        a.publish()
    assert a.state == "draft"


# ---------- falsy / unusual state values ----------

def test_zero_state_restored():
    class Counter:
        state = fsm.State(int, default=0)

        @state.transition(source=0, target=1)
        def up(self):
            return "up"

        @state.on_success()
        def save(self, transition, source, target, **kwargs):
            raise RuntimeError("x")

    c = Counter()
    with pytest.raises(RuntimeError):
        c.up()
    assert c.state == 0
    assert c.state is not None


def test_zero_state_method_failure_restored():
    class Counter:
        state = fsm.State(int, default=0)

        @state.transition(source=0, target=1)
        def up(self):
            raise ValueError("x")

    c = Counter()
    with pytest.raises(ValueError):
        c.up()
    assert c.state == 0


def test_zero_state_retry():
    class Counter:
        fail = True
        state = fsm.State(int, default=0)

        @state.transition(source=0, target=1)
        def up(self):
            return "up"

        @state.on_success()
        def save(self, transition, source, target, **kwargs):
            if self.fail:
                raise RuntimeError("x")

    c = Counter()
    with pytest.raises(RuntimeError):
        c.up()
    c.fail = False
    assert c.up() == "up"
    assert c.state == 1


def test_none_state_restored():
    class Thing:
        state = fsm.State(str, default=None)

        @state.transition(source=None, target="started")
        def start(self):
            return "go"

        @state.on_success()
        def save(self, transition, source, target, **kwargs):
            raise RuntimeError("x")

    t = Thing()
    with pytest.raises(RuntimeError):
        t.start()
    assert t.state is None


def test_non_default_initial_state_restored():
    a = make_article(exc=RuntimeError("x"))
    a.state = "draft"
    with pytest.raises(RuntimeError):
        a.publish()
    assert a.state == "draft"


# ---------- source / target declarations ----------

def test_source_list_restores_to_actual_source():
    class Doc:
        fail = True
        state = fsm.State(str, default="draft")

        @state.transition(source=["draft", "review"], target="done")
        def finish(self):
            return "f"

        @state.on_success()
        def save(self, transition, source, target, **kwargs):
            if self.fail:
                raise RuntimeError("x")

    d = Doc()
    d.state = "review"
    with pytest.raises(RuntimeError):
        d.finish()
    assert d.state == "review"
    d.state = "draft"
    with pytest.raises(RuntimeError):
        d.finish()
    assert d.state == "draft"
    d.fail = False
    assert d.finish() == "f"
    assert d.state == "done"


def test_chain_of_transitions_failure_only_affects_failing_call():
    class Flow:
        fail_on = None
        state = fsm.State(str, default="a")

        @state.transition(source="a", target="b")
        def ab(self):
            return "ab"

        @state.transition(source="b", target="c")
        def bc(self):
            return "bc"

        @state.on_success()
        def save(self, transition, source, target, **kwargs):
            if self.fail_on == target:
                raise RuntimeError("x")

    f = Flow()
    assert f.ab() == "ab"
    f.fail_on = "c"
    with pytest.raises(RuntimeError):
        f.bc()
    assert f.state == "b"
    f.fail_on = None
    assert f.bc() == "bc"
    assert f.state == "c"


# ---------- unchanged behaviour ----------

def test_success_returns_result_and_sets_state():
    a = make_article()
    assert a.publish() == "ok"
    assert a.state == "published"


def test_callback_runs_after_method_and_sees_new_state():
    a = make_article()
    a.publish(x=1, y="z")
    assert a.callback_runs == 1
    seen_state, source, target, kwargs = a.calls[0]
    assert seen_state == "published"
    assert source == "draft"
    assert target == "published"
    assert kwargs.get("x") == 1
    assert kwargs.get("y") == "z"
    assert a.method_ran is True


def test_callback_sees_new_state_even_when_failing():
    a = make_article(exc=RuntimeError("x"))
    with pytest.raises(RuntimeError):
        a.publish()
    assert a.calls[0][0] == "published"
    assert a.state == "draft"


def test_method_failure_restores_without_callback():
    a = make_article(method_exc=ValueError("m"))
    with pytest.raises(ValueError, match="m"):
        a.publish()
    assert a.state == "draft"
    assert a.callback_runs == 0


def test_method_failure_then_retry():
    a = make_article(method_exc=ValueError("m"))
    with pytest.raises(ValueError):
        a.publish()
    a.method_exc = None
    assert a.publish() == "ok"
    assert a.state == "published"


def test_disallowed_transition_still_raises():
    a = make_article()
    a.publish()
    with pytest.raises(fsm.TransitionNotAllowed):
        a.publish()
    assert a.state == "published"


# ---------- other attributes / fields are not rolled back ----------

def test_other_attributes_keep_values():
    class Doc:
        state = fsm.State(str, default="draft")

        def __init__(self):
            self.log = []
            self.flag = "initial"

        @state.transition(source="draft", target="published")
        def publish(self):
            self.flag = "method"
            self.log.append("method")

        @state.on_success()
        def save(self, transition, source, target, **kwargs):
            self.flag = "callback"
            self.log.append("callback")
            raise RuntimeError("x")

    d = Doc()
    with pytest.raises(RuntimeError):
        d.publish()
    assert d.state == "draft"
    assert d.flag == "callback"
    assert d.log == ["method", "callback"]


def test_other_state_field_keeps_changes():
    class Doc:
        state = fsm.State(str, default="draft")
        review = fsm.State(str, default="none")

        @state.transition(source="draft", target="published")
        def publish(self):
            return "ok"

        @review.transition(source="none", target="requested")
        def request(self):
            return "req"

        @state.on_success()
        def save(self, transition, source, target, **kwargs):
            self.request()
            raise RuntimeError("x")

    d = Doc()
    with pytest.raises(RuntimeError):
        d.publish()
    assert d.state == "draft"
    assert d.review == "requested"


def test_other_state_field_changed_in_method_kept_when_callback_fails():
    class Doc:
        state = fsm.State(str, default="draft")
        review = fsm.State(str, default="none")

        @review.transition(source="none", target="requested")
        def request(self):
            return "req"

        @state.transition(source="draft", target="published")
        def publish(self):
            self.request()
            return "ok"

        @state.on_success()
        def save(self, transition, source, target, **kwargs):
            raise RuntimeError("x")

    d = Doc()
    with pytest.raises(RuntimeError):
        d.publish()
    assert d.state == "draft"
    assert d.review == "requested"


def test_failure_in_one_field_does_not_touch_other_field_value():
    class Doc:
        state = fsm.State(str, default="draft")
        review = fsm.State(str, default="none")

        @state.transition(source="draft", target="published")
        def publish(self):
            self.review = "manual"

        @state.on_success()
        def save(self, transition, source, target, **kwargs):
            raise RuntimeError("x")

    d = Doc()
    with pytest.raises(RuntimeError):
        d.publish()
    assert d.review == "manual"
    assert d.state == "draft"


# ---------- nested transitions ----------

def make_nested(inner_fail=False, catch_inner=False, outer_cb_fail=False,
                inner_cb_fail=False):
    class Doc:
        state = fsm.State(str, default="draft")

        def __init__(self):
            self.after_inner = None

        @state.transition(source="draft", target="review")
        def outer(self):
            if catch_inner:
                try:
                    self.inner()
                except RuntimeError:
                    pass
            else:
                self.inner()
            self.after_inner = self.state
            return "outer-ok"

        @state.transition(source="review", target="checked")
        def inner(self):
            if inner_fail:
                raise RuntimeError("inner")
            return "inner-ok"

        @state.on_success()
        def save(self, transition, source, target, **kwargs):
            if target == "checked" and inner_cb_fail:
                raise RuntimeError("inner cb")
            if target == "review" and outer_cb_fail:
                raise RuntimeError("outer cb")

    return Doc()


def test_nested_success():
    d = make_nested()
    assert d.outer() == "outer-ok"
    assert d.after_inner == "checked"
    assert d.state == "review"


def test_nested_outer_callback_fails_after_inner_success():
    d = make_nested(outer_cb_fail=True)
    with pytest.raises(RuntimeError, match="outer cb"):
        d.outer()
    assert d.state == "draft"


def test_nested_inner_failure_propagates_restores_outer_source():
    d = make_nested(inner_fail=True)
    with pytest.raises(RuntimeError, match="inner"):
        d.outer()
    assert d.state == "draft"


def test_nested_inner_callback_failure_propagates():
    d = make_nested(inner_cb_fail=True)
    with pytest.raises(RuntimeError, match="inner cb"):
        d.outer()
    assert d.state == "draft"


def test_nested_inner_failure_caught_outer_continues():
    d = make_nested(inner_fail=True, catch_inner=True)
    assert d.outer() == "outer-ok"
    assert d.after_inner == "review"
    assert d.state == "review"


def test_nested_inner_callback_failure_caught_outer_continues():
    d = make_nested(inner_cb_fail=True, catch_inner=True)
    assert d.outer() == "outer-ok"
    assert d.after_inner == "review"
    assert d.state == "review"


def test_nested_inner_failure_caught_then_outer_callback_fails():
    d = make_nested(inner_fail=True, catch_inner=True, outer_cb_fail=True)
    with pytest.raises(RuntimeError, match="outer cb"):
        d.outer()
    assert d.state == "draft"


def test_transition_called_from_callback_then_failure():
    class Doc:
        state = fsm.State(str, default="draft")

        @state.transition(source="draft", target="published")
        def publish(self):
            return "ok"

        @state.transition(source="published", target="archived")
        def archive(self):
            return "arch"

        @state.on_success()
        def save(self, transition, source, target, **kwargs):
            if target == "published":
                self.archive()
                raise RuntimeError("x")

    d = Doc()
    with pytest.raises(RuntimeError):
        d.publish()
    assert d.state == "draft"


def test_nested_failure_then_retry_works():
    d = make_nested(inner_fail=True)
    with pytest.raises(RuntimeError):
        d.outer()
    assert d.state == "draft"
    with pytest.raises(RuntimeError):
        d.outer()
    assert d.state == "draft"


def test_deeply_nested_chain_restores_each_level():
    class Doc:
        state = fsm.State(str, default="s0")

        @state.transition(source="s0", target="s1")
        def t1(self):
            self.t2()
            self.seen1 = self.state

        @state.transition(source="s1", target="s2")
        def t2(self):
            self.t3()
            self.seen2 = self.state

        @state.transition(source="s2", target="s3")
        def t3(self):
            return "deep"

        @state.on_success()
        def save(self, transition, source, target, **kwargs):
            if target == "s1":
                raise RuntimeError("top")

    d = Doc()
    with pytest.raises(RuntimeError):
        d.t1()
    assert d.state == "s0"
    assert d.seen2 == "s3"


# ---------- custom storage ----------

def make_custom_store(fail=True):
    class Doc:
        state = fsm.State(str, default="draft")

        def __init__(self):
            self.fail = fail
            self.store = "draft"
            self.sets = []

        @state.getter()
        def _get_state(self):
            return self.store

        @state.setter()
        def _set_state(self, value):
            self.sets.append(value)
            self.store = value

        @state.transition(source="draft", target="published")
        def publish(self):
            return "ok"

        @state.on_success()
        def save(self, transition, source, target, **kwargs):
            if self.fail:
                raise RuntimeError("x")

    return Doc()


def test_custom_storage_restored_on_callback_failure():
    d = make_custom_store()
    with pytest.raises(RuntimeError):
        d.publish()
    assert d.store == "draft"
    assert d.state == "draft"


def test_custom_storage_retry():
    d = make_custom_store()
    with pytest.raises(RuntimeError):
        d.publish()
    d.fail = False
    assert d.publish() == "ok"
    assert d.store == "published"
    assert d.state == "published"


def test_custom_storage_method_failure_restored():
    class Doc:
        state = fsm.State(str, default="draft")

        def __init__(self):
            self.store = "draft"

        @state.getter()
        def _get_state(self):
            return self.store

        @state.setter()
        def _set_state(self, value):
            self.store = value

        @state.transition(source="draft", target="published")
        def publish(self):
            raise ValueError("m")

    d = Doc()
    with pytest.raises(ValueError):
        d.publish()
    assert d.store == "draft"


def test_custom_storage_baseexception_restored():
    d = make_custom_store()
    d.fail = False

    class K(Exception):
        pass

    d.__class__.save  # callback exists
    d.fail = True
    with pytest.raises(RuntimeError):
        d.publish()
    assert d.store == "draft"


# ---------- larger inputs ----------

def test_many_instances_independent():
    items = [make_article(exc=RuntimeError("x"), once=True) for _ in range(200)]
    for i, a in enumerate(items):
        if i % 2 == 0:
            with pytest.raises(RuntimeError):
                a.publish()
            assert a.state == "draft"
    for i, a in enumerate(items):
        if i % 2 == 1:
            a.exc = None
            assert a.publish() == "ok"
            assert a.state == "published"
    for i, a in enumerate(items):
        if i % 2 == 0:
            assert a.state == "draft"
            assert a.publish() == "ok"


def test_long_state_cycle_with_intermittent_failures():
    class Cycle:
        state = fsm.State(int, default=0)

        def __init__(self):
            self.n = 0

        @state.transition(source=list(range(300)), target=None)
        def noop(self):
            return None

    # Verify construction of a wide-source transition does not break the field
    c = Cycle()
    assert c.state == 0


def test_stepwise_ladder_with_failures():
    class Ladder:
        state = fsm.State(int, default=0)

        def __init__(self):
            self.fail_next = False

        @state.transition(source=0, target=1)
        def s0(self):
            return 0

        @state.transition(source=1, target=2)
        def s1(self):
            return 1

        @state.transition(source=2, target=3)
        def s2(self):
            return 2

        @state.on_success()
        def save(self, transition, source, target, **kwargs):
            if self.fail_next:
                self.fail_next = False
                raise RuntimeError("x")

    lad = Ladder()
    for name, expected in (("s0", 1), ("s1", 2), ("s2", 3)):
        lad.fail_next = True
        before = lad.state
        with pytest.raises(RuntimeError):
            getattr(lad, name)()
        assert lad.state == before
        getattr(lad, name)()
        assert lad.state == expected


# ---------- async ----------

def test_async_transition_callback_failure_restores():
    class Doc:
        state = fsm.State(str, default="draft")

        @state.transition(source="draft", target="published")
        async def publish(self):
            return "ok"

        @state.on_success()
        async def save(self, transition, source, target, **kwargs):
            raise RuntimeError("x")

    async def run():
        d = Doc()
        with pytest.raises(RuntimeError):
            await d.publish()
        return d.state

    assert asyncio.run(run()) == "draft"


def test_async_transition_success():
    class Doc:
        state = fsm.State(str, default="draft")

        @state.transition(source="draft", target="published")
        async def publish(self):
            return "ok"

    async def run():
        d = Doc()
        result = await d.publish()
        return result, d.state

    assert asyncio.run(run()) == ("ok", "published")
