import asyncio
from enum import Enum

import pytest

import django_fsm as fsm


class Stage(Enum):
    NEW = "new"
    LIVE = "live"
    OLD = "old"


class CustomBase(BaseException):
    pass


class Doc:
    state = fsm.State(Stage, default=Stage.NEW)

    def __init__(self, *errors):
        self.errors = list(errors)
        self.calls = []
        self.body_runs = 0

    @state.transition(source=Stage.NEW, target=Stage.LIVE)
    def publish(self, **kwargs):
        self.body_runs += 1
        return "published"

    @state.transition(
        source=Stage.NEW, target=fsm.State.RETURN_VALUE(Stage.LIVE, Stage.OLD)
    )
    def decide(self):
        return Stage.OLD

    @state.transition(source=Stage.NEW, target=fsm.State.RETURN_VALUE())
    def decide_any(self):
        return Stage.LIVE

    @state.transition(
        source=Stage.NEW,
        target=fsm.State.GET_STATE(
            lambda self, *args, **kwargs: Stage.OLD, states=[Stage.OLD]
        ),
    )
    def route(self):
        return "routed"

    @state.transition(source=Stage.NEW)
    def touch(self):
        return "touched"

    @state.transition(source=fsm.State.ANY, target=Stage.OLD)
    def archive(self):
        return "archived"

    @state.transition(source=[Stage.LIVE, Stage.OLD], target=Stage.NEW)
    def reset(self):
        return "reset"

    @state.transition(source=Stage.NEW, target=Stage.LIVE)
    def broken(self):
        raise ValueError("body")

    @state.on_success()
    def saved(self, transition, source, target, **kwargs):
        self.calls.append((source, target, self.state, kwargs))
        if self.errors:
            error = self.errors.pop(0)
            if error is not None:
                raise error


FORMS = [
    ("publish", "published", Stage.LIVE),
    ("decide", Stage.OLD, Stage.OLD),
    ("decide_any", Stage.LIVE, Stage.LIVE),
    ("route", "routed", Stage.OLD),
    ("touch", "touched", Stage.NEW),
    ("archive", "archived", Stage.OLD),
]


@pytest.mark.parametrize("name", [form[0] for form in FORMS])
def test_s1_every_target_form_rolls_back(name):
    doc = Doc(RuntimeError("x"))
    with pytest.raises(RuntimeError):
        getattr(doc, name)()
    assert len(doc.calls) == 1
    assert doc.state is Stage.NEW


@pytest.mark.parametrize(
    "setup, name, expected",
    [
        ("publish", "reset", Stage.LIVE),
        ("archive", "reset", Stage.OLD),
        ("publish", "archive", Stage.LIVE),
    ],
)
def test_s1_returns_to_actual_previous_state(setup, name, expected):
    doc = Doc(None, RuntimeError("x"))
    getattr(doc, setup)()
    with pytest.raises(RuntimeError):
        getattr(doc, name)()
    assert doc.state is expected


@pytest.mark.parametrize("initial", [0, None])
def test_s1_falsy_state_values(initial):
    class Item:
        state = fsm.State(int, default=initial)

        @state.transition(source=fsm.State.ANY, target=5)
        def go(self):
            pass

        @state.on_success()
        def saved(self, transition, source, target):
            raise RuntimeError("x")

    item = Item()
    with pytest.raises(RuntimeError):
        item.go()
    assert item.state == initial


@pytest.mark.parametrize("name", ["publish", "decide", "route"])
@pytest.mark.parametrize(
    "kind",
    [ValueError, KeyboardInterrupt, SystemExit, asyncio.CancelledError, CustomBase],
)
def test_s2_any_exception_kind(name, kind):
    error = kind("stop")
    doc = Doc(error)
    with pytest.raises(kind) as caught:
        getattr(doc, name)()
    assert caught.value is error
    assert doc.state is Stage.NEW


@pytest.mark.parametrize("name", ["plain", "returned"])
def test_s2_async_callback_on_sync_transition(name):
    class Item:
        state = fsm.State(str, default="new")

        @state.transition(source="new", target="done")
        def plain(self):
            return None

        @state.transition(source="new", target=fsm.State.RETURN_VALUE("done"))
        def returned(self):
            return "done"

        @state.on_success()
        async def saved(self, transition, source, target):
            pass

    item = Item()
    with pytest.raises(TypeError):
        getattr(item, name)()
    assert item.state == "new"


@pytest.mark.parametrize("name, result, target", FORMS)
def test_s3_retry_succeeds(name, result, target):
    doc = Doc(RuntimeError("one"), RuntimeError("two"))
    for _ in range(2):
        with pytest.raises(RuntimeError):
            getattr(doc, name)()
        assert doc.state is Stage.NEW
        assert getattr(doc, name).can_proceed()
    assert getattr(doc, name)() == result
    assert doc.state is target
    assert len(doc.calls) == 3


def test_s3_usual_rules_apply_after_retry():
    doc = Doc(RuntimeError("x"))
    with pytest.raises(RuntimeError):
        doc.publish()
    with pytest.raises(fsm.TransitionNotAllowed):
        doc.reset()
    doc.publish()
    with pytest.raises(fsm.TransitionNotAllowed):
        doc.publish()
    assert doc.state is Stage.LIVE


class Stored:
    state = fsm.State(Stage, default=Stage.NEW)

    def __init__(self, raw):
        self.raw = raw
        self.fail = True

    @state.getter()
    def _read(self):
        return Stage(self.raw) if self.raw else None

    @state.setter()
    def _write(self, value):
        self.raw = value.value

    @state.transition(source=[Stage.NEW, Stage.OLD], target=Stage.LIVE)
    def publish(self):
        return "ok"

    @state.transition(
        source=[Stage.NEW, Stage.OLD], target=fsm.State.RETURN_VALUE(Stage.LIVE)
    )
    def decide(self):
        return Stage.LIVE

    @state.on_success()
    def saved(self, transition, source, target):
        if self.fail:
            raise RuntimeError("x")


@pytest.mark.parametrize("name", ["publish", "decide"])
@pytest.mark.parametrize("raw", ["new", "old"])
def test_s4_custom_storage_rolls_back(name, raw):
    item = Stored(raw)
    with pytest.raises(RuntimeError):
        getattr(item, name)()
    assert item.raw == raw
    assert item.state is Stage(raw)
    item.fail = False
    getattr(item, name)()
    assert item.raw == "live"


class Order:
    state = fsm.State(str, default="new")

    def __init__(self, mode):
        self.mode = mode

    @state.transition(source="new", target="paid")
    def pay(self):
        return "paid-result"

    @state.transition(source="paid", target="shipped")
    def ship(self):
        return "shipped-result"

    @state.transition(source="new", target="paid")
    def express(self):
        self.ship()
        return "express-result"

    @state.on_success()
    def saved(self, transition, source, target):
        if target == "shipped":
            if self.mode in ("inner", "caught"):
                raise RuntimeError("inner")
        elif self.mode == "body":
            raise RuntimeError("outer")
        elif self.mode == "caught":
            try:
                self.ship()
            except RuntimeError:
                self.seen = self.state
        else:
            self.ship()
            if self.mode == "outer":
                raise RuntimeError("outer")


@pytest.mark.parametrize(
    "mode, name", [("outer", "pay"), ("inner", "pay"), ("body", "express")]
)
def test_s5_nested_failure_returns_to_state_before_outer_call(mode, name):
    order = Order(mode)
    with pytest.raises(RuntimeError):
        getattr(order, name)()
    assert order.state == "new"


def test_s5_caught_inner_failure_lets_outer_carry_on():
    order = Order("caught")
    assert order.pay() == "paid-result"
    assert order.seen == "paid"
    assert order.state == "paid"


def test_s6_callback_arguments_and_timing():
    doc = Doc()
    assert doc.publish(reason="ready") == "published"
    assert doc.calls == [(Stage.NEW, Stage.LIVE, Stage.LIVE, {"reason": "ready"})]
    assert doc.body_runs == 1
    assert doc.state is Stage.LIVE


def test_s6_body_failure_restores_without_callback():
    doc = Doc()
    with pytest.raises(ValueError):
        doc.broken()
    assert doc.state is Stage.NEW
    assert doc.calls == []


def test_s6_other_attributes_and_state_fields_are_kept():
    class Item:
        state = fsm.State(str, default="new")
        review = fsm.State(str, default="open")
        body = callback = False

        @review.transition(source="open", target="closed")
        def close(self):
            pass

        @state.transition(source="new", target="done")
        def finish(self):
            self.body = True

        @state.on_success()
        def saved(self, transition, source, target):
            self.callback = True
            self.close()
            raise RuntimeError("x")

    item = Item()
    with pytest.raises(RuntimeError):
        item.finish()
    assert item.state == "new"
    assert item.review == "closed"
    assert item.body and item.callback


def test_s6_async_transition_still_rolls_back():
    class Item:
        state = fsm.State(str, default="new")
        fail = True

        @state.transition(source="new", target="done")
        async def finish(self):
            return "ok"

        @state.on_success()
        async def saved(self, transition, source, target):
            if self.fail:
                raise RuntimeError("x")

    async def scenario():
        item = Item()
        with pytest.raises(RuntimeError):
            await item.finish()
        assert item.state == "new"
        item.fail = False
        assert await item.finish() == "ok"
        assert item.state == "done"

    asyncio.run(scenario())
