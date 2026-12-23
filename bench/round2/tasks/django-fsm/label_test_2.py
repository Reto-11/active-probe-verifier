import asyncio

import pytest

import django_fsm as fsm
from django_fsm.base import TransitionNotAllowed

RETURN_VALUE = fsm.State.RETURN_VALUE
GET_STATE = fsm.State.GET_STATE
ANY = fsm.State.ANY
_NO_TARGET = object()


class Boom(Exception):
    pass


class Halt(BaseException):
    pass


def make_machine(default, source, target=_NO_TARGET, result='ok', exc=None):
    transition_kwargs = {} if target is _NO_TARGET else {'target': target}

    class Machine:
        state = fsm.State(object, default=default)

        def __init__(self):
            self.fail = True
            self.seen = []

        @state.transition(source=source, **transition_kwargs)
        def go(self, *args, **kwargs):
            return result

        @state.on_success()
        def saved(self, transition, source, target, **kwargs):
            self.seen.append((source, target, dict(kwargs), self.state))
            if self.fail:
                raise exc() if exc is not None else Boom('save failed')

    return Machine


S1_CASES = [
    pytest.param('draft', 'draft', 'published', 'ok', id='plain-str'),
    pytest.param(0, 0, 1, 'ok', id='zero-default'),
    pytest.param(None, None, 'x', 'ok', id='none-default'),
    pytest.param('b', ['a', 'b'], 'c', 'ok', id='source-list'),
    pytest.param('c', ANY, 'z', 'ok', id='source-any'),
    pytest.param('draft', 'draft', RETURN_VALUE('x', 'y'), 'x', id='return-value'),
    pytest.param('draft', 'draft', GET_STATE(lambda inst, *a, **k: 'x', states=['x']), 'ok', id='get-state'),
    pytest.param('draft', 'draft', _NO_TARGET, 'ok', id='no-target'),
]


@pytest.mark.parametrize('default, source, target, result', S1_CASES)
def test_s1_failed_callback_restores_prior_state(default, source, target, result):
    machine = make_machine(default, source, target, result)()
    with pytest.raises(Boom):
        machine.go(1, flag=True)
    assert machine.state == default
    assert type(machine.state) is type(default)
    assert len(machine.seen) == 1


class Counter:
    state = fsm.State(int, default=5)

    def __init__(self):
        self.fail = False

    @state.transition(source=5, target=0)
    def reset(self):
        return 'reset'

    @state.transition(source=0, target=1)
    def bump(self):
        return 'bumped'

    @state.on_success()
    def saved(self, transition, source, target, **kwargs):
        if self.fail:
            raise Boom('save failed')


def test_s1_zero_reached_by_earlier_transition_is_restored():
    counter = Counter()
    assert counter.reset() == 'reset'
    assert counter.state == 0
    counter.fail = True
    with pytest.raises(Boom):
        counter.bump()
    assert counter.state == 0
    assert type(counter.state) is int
    counter.fail = False
    assert counter.bump() == 'bumped'
    assert counter.state == 1


class Nullable:
    state = fsm.State(object, default='a')

    def __init__(self):
        self.fail = False

    @state.transition(source='a', target=RETURN_VALUE())
    def clear(self):
        return None

    @state.transition(source=None, target='b')
    def fill(self):
        return 'filled'

    @state.on_success()
    def saved(self, transition, source, target, **kwargs):
        if self.fail:
            raise Boom('save failed')


def test_s1_none_reached_by_earlier_transition_is_restored():
    item = Nullable()
    item.clear()
    assert item.state is None
    item.fail = True
    with pytest.raises(Boom):
        item.fill()
    assert item.state is None
    item.fail = False
    assert item.fill() == 'filled'
    assert item.state == 'b'


@pytest.mark.parametrize('exc_type', [KeyboardInterrupt, SystemExit, Halt])
def test_s2_base_exception_restores_state_and_propagates(exc_type):
    raised = exc_type()
    machine = make_machine(0, 0, 1, exc=lambda: raised)()
    caught = None
    try:
        machine.go()
    except BaseException as error:
        caught = error
    assert caught is raised
    assert machine.state == 0
    assert type(machine.state) is int


def test_s2_callback_exception_reaches_caller_as_same_object():
    raised = Boom('db down')
    machine = make_machine('draft', 'draft', 'published', exc=lambda: raised)()
    with pytest.raises(Boom) as info:
        machine.go()
    assert info.value is raised
    assert machine.state == 'draft'


@pytest.mark.parametrize('target', ['published', RETURN_VALUE('published')], ids=['plain', 'return-value'])
def test_s2_async_callback_on_sync_transition_restores_state(target):
    class Doc:
        state = fsm.State(str, default='draft')

        @state.transition(source='draft', target=target)
        def publish(self):
            return 'published'

        @state.on_success()
        async def saved(self, transition, source, target, **kwargs):
            return None

    doc = Doc()
    with pytest.raises(TypeError):
        doc.publish()
    assert doc.state == 'draft'
    with pytest.raises(TypeError):
        doc.publish()
    assert doc.state == 'draft'


class Pipeline:
    state = fsm.State(str, default='draft')

    def __init__(self):
        self.fail = True
        self.seen = []

    @state.transition(source='draft', target='published')
    def publish(self, **kwargs):
        return 'ok'

    @state.transition(source='published', target='archived')
    def archive(self):
        return 'archived'

    @state.on_success()
    def saved(self, transition, source, target, **kwargs):
        self.seen.append((source, target, kwargs, self.state))
        if self.fail:
            raise Boom('save failed')


def test_s3_retry_after_failure_completes():
    item = Pipeline()
    with pytest.raises(Boom):
        item.publish(note='x')
    assert item.state == 'draft'
    item.fail = False
    assert item.publish(note='y') == 'ok'
    assert item.state == 'published'
    assert item.seen[-1] == ('draft', 'published', {'note': 'y'}, 'published')


def test_s3_repeated_failures_then_success():
    item = Pipeline()
    for _ in range(3):
        with pytest.raises(Boom):
            item.publish()
        assert item.state == 'draft'
    item.fail = False
    assert item.publish() == 'ok'
    assert item.state == 'published'
    assert len(item.seen) == 4


def test_s3_transitions_from_target_not_allowed_after_failure():
    item = Pipeline()
    with pytest.raises(Boom):
        item.publish()
    with pytest.raises(TransitionNotAllowed):
        item.archive()
    assert item.state == 'draft'
    item.fail = False
    item.publish()
    assert item.archive() == 'archived'
    assert item.state == 'archived'


class Stored:
    state = fsm.State(str)

    def __init__(self, status):
        self.data = {'status': status}
        self.exc = Boom('save failed')

    @state.getter()
    def read_state(self):
        return self.data['status']

    @state.setter()
    def write_state(self, value):
        self.data['status'] = value

    @state.transition(source='draft', target='published')
    def publish(self):
        return 'ok'

    @state.on_success()
    def saved(self, transition, source, target, **kwargs):
        if self.exc is not None:
            raise self.exc


def test_s4_custom_storage_restored():
    item = Stored('draft')
    with pytest.raises(Boom):
        item.publish()
    assert item.data['status'] == 'draft'
    assert item.state == 'draft'
    item.exc = None
    assert item.publish() == 'ok'
    assert item.data['status'] == 'published'


def test_s4_custom_storage_restored_on_keyboard_interrupt():
    item = Stored('draft')
    raised = KeyboardInterrupt()
    item.exc = raised
    caught = None
    try:
        item.publish()
    except BaseException as error:
        caught = error
    assert caught is raised
    assert item.data['status'] == 'draft'
    assert item.state == 'draft'


class Record:
    def __init__(self, level):
        self.level = level


class Leveled:
    state = fsm.State(int)

    def __init__(self, level):
        self.record = Record(level)
        self.fail = True

    @state.getter()
    def read_level(self):
        return self.record.level

    @state.setter()
    def write_level(self, value):
        self.record.level = value

    @state.transition(source=0, target=RETURN_VALUE(1, 2))
    def raise_level(self):
        return 2

    @state.on_success()
    def saved(self, transition, source, target, **kwargs):
        if self.fail:
            raise Boom('save failed')


def test_s4_custom_storage_zero_with_return_value_target():
    item = Leveled(0)
    with pytest.raises(Boom):
        item.raise_level()
    assert item.record.level == 0
    assert type(item.record.level) is int
    assert item.state == 0
    item.fail = False
    assert item.raise_level() == 2
    assert item.record.level == 2


class Flow:
    state = fsm.State(str, default='a')

    def __init__(self, fail_targets=(), catch_inner=False, inner_in_callback=False):
        self.fail_targets = set(fail_targets)
        self.catch_inner = catch_inner
        self.inner_in_callback = inner_in_callback
        self.log = []

    def _run_inner(self):
        if self.catch_inner:
            try:
                self.inner()
            except Boom:
                self.log.append('caught')
        else:
            self.inner()

    @state.transition(source='a', target='b')
    def outer(self):
        if not self.inner_in_callback:
            self._run_inner()
        return 'outer-done'

    @state.transition(source='b', target='c')
    def inner(self):
        return 'inner-done'

    @state.on_success()
    def saved(self, transition, source, target, **kwargs):
        self.log.append((source, target))
        if target == 'b' and self.inner_in_callback:
            self._run_inner()
        if target in self.fail_targets:
            raise Boom(target)


def test_s5_inner_success_then_outer_callback_fails():
    flow = Flow(fail_targets={'b'})
    with pytest.raises(Boom) as info:
        flow.outer()
    assert info.value.args == ('b',)
    assert flow.state == 'a'
    assert flow.log == [('b', 'c'), ('a', 'b')]


def test_s5_caught_inner_failure_lets_outer_complete():
    flow = Flow(fail_targets={'c'}, catch_inner=True)
    assert flow.outer() == 'outer-done'
    assert flow.state == 'b'
    assert flow.log == [('b', 'c'), 'caught', ('a', 'b')]


def test_s5_uncaught_inner_failure_restores_outer_source():
    flow = Flow(fail_targets={'c'})
    with pytest.raises(Boom) as info:
        flow.outer()
    assert info.value.args == ('c',)
    assert flow.state == 'a'
    assert flow.log == [('b', 'c')]


def test_s5_transition_inside_callback_then_callback_fails():
    flow = Flow(fail_targets={'b'}, inner_in_callback=True)
    with pytest.raises(Boom):
        flow.outer()
    assert flow.state == 'a'
    assert flow.log == [('a', 'b'), ('b', 'c')]


def test_s5_failed_transition_inside_callback_caught():
    flow = Flow(fail_targets={'c'}, catch_inner=True, inner_in_callback=True)
    assert flow.outer() == 'outer-done'
    assert flow.state == 'b'
    assert flow.log == [('a', 'b'), ('b', 'c'), 'caught']


class Deep:
    state = fsm.State(str, default='a')

    def __init__(self):
        self.log = []

    @state.transition(source='a', target='b')
    def top(self):
        try:
            self.middle()
        except Boom:
            self.log.append('caught')
        return 'top'

    @state.transition(source='b', target='c')
    def middle(self):
        self.bottom()
        return 'middle'

    @state.transition(source='c', target='d')
    def bottom(self):
        return 'bottom'

    @state.on_success()
    def saved(self, transition, source, target, **kwargs):
        self.log.append((source, target))
        if target == 'c':
            raise Boom(target)


def test_s5_three_levels_middle_failure_returns_to_its_own_source():
    deep = Deep()
    assert deep.top() == 'top'
    assert deep.state == 'b'
    assert deep.log == [('c', 'd'), ('b', 'c'), 'caught', ('a', 'b')]


class Two:
    status = fsm.State(str, default='new')
    phase = fsm.State(int, default=0)

    def __init__(self):
        self.fail = True

    @status.transition(source='new', target='done')
    def finish(self):
        self.note = 'written'
        self.advance()
        return 'finished'

    @phase.transition(source=0, target=1)
    def advance(self):
        return None

    @status.on_success()
    def status_saved(self, transition, source, target, **kwargs):
        self.extra = 'callback-wrote'
        if self.fail:
            raise Boom('save failed')


def test_s6_only_failing_state_field_is_restored():
    item = Two()
    with pytest.raises(Boom):
        item.finish()
    assert item.status == 'new'
    assert item.phase == 1
    assert item.note == 'written'
    assert item.extra == 'callback-wrote'


class Recorder:
    state = fsm.State(str, default='draft')

    def __init__(self):
        self.log = []
        self.returned = None

    @state.transition(source='draft', target='published')
    def publish(self, *, by, when=None):
        self.log.append('method')
        self.returned = {'by': by}
        return self.returned

    @state.on_success()
    def saved(self, transition, source, target, **kwargs):
        self.log.append(('callback', source, target, kwargs, self.state))
        return 'callback-result'


def test_s6_successful_call_timing_arguments_and_result():
    item = Recorder()
    result = item.publish(by='ann', when=3)
    assert result is item.returned
    assert item.state == 'published'
    assert item.log == [
        'method',
        ('callback', 'draft', 'published', {'by': 'ann', 'when': 3}, 'published'),
    ]


@pytest.mark.parametrize('target', ['published', RETURN_VALUE('published')], ids=['plain', 'return-value'])
def test_s6_method_failure_restores_without_callback(target):
    class Doc:
        state = fsm.State(str, default='draft')

        def __init__(self):
            self.callback_ran = False
            self.touched = False

        @state.transition(source='draft', target=target)
        def publish(self):
            self.touched = True
            raise Boom('method')

        @state.on_success()
        def saved(self, transition, source, target, **kwargs):
            self.callback_ran = True

    doc = Doc()
    with pytest.raises(Boom):
        doc.publish()
    assert doc.state == 'draft'
    assert doc.touched is True
    assert doc.callback_ran is False


class AsyncDoc:
    state = fsm.State(str, default='draft')

    def __init__(self):
        self.fail = True

    @state.transition(source='draft', target='published')
    async def publish(self):
        return 'ok'

    @state.on_success()
    async def saved(self, transition, source, target, **kwargs):
        if self.fail:
            raise Boom('save failed')


def test_s6_async_transition_still_rolls_back():
    doc = AsyncDoc()

    async def main():
        with pytest.raises(Boom):
            await doc.publish()
        assert doc.state == 'draft'
        doc.fail = False
        assert await doc.publish() == 'ok'
        assert doc.state == 'published'

    asyncio.run(main())


def test_s6_return_value_callback_sees_resolved_target():
    machine = make_machine('draft', 'draft', RETURN_VALUE('x', 'y'), 'y')()
    machine.fail = False
    assert machine.go() == 'y'
    assert machine.state == 'y'
    assert machine.seen == [('draft', 'y', {}, 'y')]


def test_s6_other_instances_unaffected():
    machine_cls = make_machine('draft', 'draft', 'published')
    first = machine_cls()
    second = machine_cls()
    second.fail = False
    assert second.go() == 'ok'
    with pytest.raises(Boom):
        first.go()
    assert first.state == 'draft'
    assert second.state == 'published'
