import asyncio
import dataclasses
import importlib
import importlib.util
import sys
from contextvars import ContextVar
from types import ModuleType, SimpleNamespace
from typing import Annotated, Any, Callable

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import Runnable
from langchain_core.runnables.config import ensure_config
from langchain_core.tools import tool
from pydantic import BaseModel


def _install_core_stand_ins():
    '''Stand in for the `langgraph` core package, which is not a dependency.'''

    class RunnableCallable(Runnable):
        def __init__(self, func, afunc=None, *, name=None, tags=None, **_):
            self.func = func
            self.afunc = afunc
            self.name = name
            self.tags = tags

        def invoke(self, input, config=None, **_):
            config = ensure_config(config)
            runtime = config['configurable']['__pregel_runtime']
            return self.func(input, config, runtime=runtime)

        async def ainvoke(self, input, config=None, **_):
            config = ensure_config(config)
            runtime = config['configurable']['__pregel_runtime']
            return await self.afunc(input, config, runtime=runtime)

    class Command:
        PARENT = '__parent__'

        def __class_getitem__(cls, item):
            return cls

    known = {
        'langgraph._internal': {},
        'langgraph._internal._constants': {
            'CONF': 'configurable',
            'CONFIG_KEY_READ': '__pregel_read',
        },
        'langgraph._internal._runnable': {'RunnableCallable': RunnableCallable},
        'langgraph.errors': {},
        'langgraph.graph': {},
        'langgraph.graph.message': {'REMOVE_ALL_MESSAGES': '__remove_all__'},
        'langgraph.pregel': {},
        'langgraph.pregel._tools': {
            '_tool_call_writer': ContextVar('_tool_call_writer', default=None)
        },
        'langgraph.runtime': {},
        'langgraph.store': {},
        'langgraph.store.base': {},
        'langgraph.types': {
            'Command': Command,
            'StreamWriter': Callable[[Any], None],
        },
    }

    def add_module(name, attrs):
        module = ModuleType(name)
        vars(module).update(attrs)

        def fallback(attr):
            if not attr[0].isupper():
                raise AttributeError(attr)
            value = attr if attr.isupper() else type(attr, (Exception,), {})
            setattr(module, attr, value)
            return value

        module.__getattr__ = fallback
        sys.modules[name] = module

    for name, attrs in known.items():
        try:
            importlib.import_module(name)
        except ImportError:
            add_module(name, attrs)

    if 'langgraph.prebuilt' not in sys.modules:
        spec = importlib.util.find_spec('langgraph.prebuilt')
        package = ModuleType('langgraph.prebuilt')
        package.__path__ = list(spec.submodule_search_locations)
        package.__spec__ = spec
        sys.modules['langgraph.prebuilt'] = package


try:
    import langgraph.graph  # noqa: F401
except ImportError:
    _install_core_stand_ins()

from langgraph.prebuilt.tool_node import (  # noqa: E402
    InjectedState,
    ToolCallRequest,
    ToolNode,
    ToolRuntime,
)


SEEN: list = []


@tool
def read_note(note: Annotated[str, InjectedState('note')], runtime: ToolRuntime) -> str:
    '''Read the note.'''
    return f"{note} / {runtime.state['note']}"


@tool
def echo(
    text: str,
    note: Annotated[str, InjectedState('note')],
    runtime: ToolRuntime,
) -> str:
    '''Echo text with the note.'''
    return f"{text} | {note} | {runtime.state['note']}"


@tool
def probe(runtime: ToolRuntime, injected: Annotated[Any, InjectedState()]) -> str:
    '''Record the states seen.'''
    SEEN.append((injected, runtime.state))
    return 'ok'


class NoteModel(BaseModel):
    messages: list[Any]
    note: str = ''


@pytest.fixture(autouse=True)
def _clear_seen():
    SEEN.clear()
    yield
    SEEN.clear()


def _config():
    runtime = SimpleNamespace(
        context=None,
        store=None,
        stream_writer=lambda _: None,
        execution_info=None,
        server_info=None,
    )
    return {'configurable': {'__pregel_runtime': runtime}}


def _call(name, id_='call_1', **args):
    return {'name': name, 'args': args, 'id': id_, 'type': 'tool_call'}


def _messages(result):
    if isinstance(result, dict):
        return result['messages']
    if isinstance(result, list):
        return result
    return result.messages


def _tool_messages(result):
    return [m for m in _messages(result) if getattr(m, 'type', None) == 'tool']


def _run(node, calls, extra=None, state=None):
    if state is None:
        state = {'messages': [AIMessage('', tool_calls=calls)]}
        state.update(extra or {})
    return node.invoke(state, _config())


def _arun(node, calls, extra=None):
    state = {'messages': [AIMessage('', tool_calls=calls)]}
    state.update(extra or {})
    return asyncio.run(node.ainvoke(state, _config()))


def _capture(tools=None, calls=None, extra=None):
    captured = []

    def wrap(request, execute):
        captured.append(request)
        return execute(request)

    node = ToolNode(tools or [probe], wrap_tool_call=wrap)
    _run(node, calls or [_call('probe')], extra if extra is not None else {'note': 'old'})
    return captured[0]


def _other_fields_equal(a, b):
    if dataclasses.is_dataclass(a):
        names = [f.name for f in dataclasses.fields(a)]
    else:
        names = list(vars(a))
    for n in names:
        if n == 'state':
            continue
        x, y = getattr(a, n), getattr(b, n)
        assert x is y or x == y, n


# ---------------------------------------------------------------- reported case


def test_reported_case_sync():
    def wrap(request, execute):
        return execute(request.override(state={**request.state, 'note': 'new'}))

    node = ToolNode([read_note], wrap_tool_call=wrap)
    result = _run(node, [_call('read_note')], {'note': 'old'})
    assert _tool_messages(result)[-1].content == 'new / new'


def test_reported_case_async_wrapper():
    async def wrap(request, execute):
        return await execute(request.override(state={**request.state, 'note': 'new'}))

    node = ToolNode([read_note], awrap_tool_call=wrap)
    result = _arun(node, [_call('read_note')], {'note': 'old'})
    assert _tool_messages(result)[-1].content == 'new / new'


def test_reported_case_sync_wrapper_via_async_invoke():
    def wrap(request, execute):
        return execute(request.override(state={**request.state, 'note': 'new'}))

    node = ToolNode([read_note], wrap_tool_call=wrap)
    result = _arun(node, [_call('read_note')], {'note': 'old'})
    assert _tool_messages(result)[-1].content == 'new / new'


def test_no_override_keeps_old_state_everywhere():
    def wrap(request, execute):
        return execute(request)

    node = ToolNode([read_note], wrap_tool_call=wrap)
    result = _run(node, [_call('read_note')], {'note': 'old'})
    assert _tool_messages(result)[-1].content == 'old / old'


def test_override_state_with_tool_call_args_change():
    def wrap(request, execute):
        call = {**request.tool_call, 'args': {'text': 'hi'}}
        return execute(
            request.override(
                tool_call=call, state={**request.state, 'note': 'new'}
            )
        )

    node = ToolNode([echo], wrap_tool_call=wrap)
    result = _run(node, [_call('echo', text='orig')], {'note': 'old'})
    assert _tool_messages(result)[-1].content == 'hi | new | new'


def test_override_state_then_tool_call_in_separate_calls():
    def wrap(request, execute):
        r = request.override(state={**request.state, 'note': 'new'})
        r = r.override(tool_call={**r.tool_call, 'args': {'text': 'hi'}})
        return execute(r)

    node = ToolNode([echo], wrap_tool_call=wrap)
    result = _run(node, [_call('echo', text='orig')], {'note': 'old'})
    assert _tool_messages(result)[-1].content == 'hi | new | new'


def test_override_tool_call_then_state_in_separate_calls():
    def wrap(request, execute):
        r = request.override(tool_call={**request.tool_call, 'args': {'text': 'hi'}})
        r = r.override(state={**request.state, 'note': 'new'})
        return execute(r)

    node = ToolNode([echo], wrap_tool_call=wrap)
    result = _run(node, [_call('echo', text='orig')], {'note': 'old'})
    assert _tool_messages(result)[-1].content == 'hi | new | new'


def test_chained_state_overrides_last_wins():
    def wrap(request, execute):
        r = request.override(state={**request.state, 'note': 'first'})
        r = r.override(state={**request.state, 'note': 'second'})
        return execute(r)

    node = ToolNode([read_note], wrap_tool_call=wrap)
    result = _run(node, [_call('read_note')], {'note': 'old'})
    assert _tool_messages(result)[-1].content == 'second / second'


def test_override_tool_call_only_keeps_both_states():
    def wrap(request, execute):
        return execute(request.override(tool_call={**request.tool_call, 'args': {'text': 'x'}}))

    node = ToolNode([echo], wrap_tool_call=wrap)
    result = _run(node, [_call('echo', text='orig')], {'note': 'old'})
    assert _tool_messages(result)[-1].content == 'x | old | old'


# ---------------------------------------------------------------- request-level


def test_request_state_and_runtime_state_equal_override():
    req = _capture()
    new = {'messages': [], 'note': 'new'}
    out = req.override(state=new)
    assert out.state is new
    assert out.runtime.state is new


def test_override_empty_dict_request_level():
    req = _capture()
    new = {}
    out = req.override(state=new)
    assert out.state is new
    assert out.runtime.state is new
    assert out.runtime.state == {}


def test_override_empty_list_request_level():
    req = _capture()
    new = []
    out = req.override(state=new)
    assert out.state is new
    assert out.runtime.state is new


def test_override_list_request_level():
    req = _capture()
    new = [HumanMessage('a')]
    out = req.override(state=new)
    assert out.state is new
    assert out.runtime.state is new


def test_override_basemodel_request_level():
    req = _capture()
    new = NoteModel(messages=[], note='m')
    out = req.override(state=new)
    assert out.state is new
    assert out.runtime.state is new


def test_override_returns_new_request_and_keeps_original():
    req = _capture()
    old_state = req.state
    old_rt = req.runtime
    old_rt_state = req.runtime.state
    snapshot = dict(old_state)
    out = req.override(state={'messages': [], 'note': 'new'})
    assert out is not req
    assert out.runtime is not old_rt
    assert req.state is old_state
    assert req.runtime is old_rt
    assert req.runtime.state is old_rt_state
    assert req.state['note'] == 'old'
    assert req.runtime.state['note'] == 'old'
    assert dict(old_state) == snapshot


def test_override_state_does_not_mutate_new_state_or_old_dicts():
    req = _capture()
    new = {'messages': [], 'note': 'new'}
    copy = dict(new)
    req.override(state=new)
    assert new == copy


def test_other_runtime_fields_unchanged():
    req = _capture()
    out = req.override(state={'messages': [], 'note': 'new'})
    _other_fields_equal(req.runtime, out.runtime)
    assert type(out.runtime) is type(req.runtime)
    assert out.runtime.tool_call_id == req.runtime.tool_call_id
    assert out.runtime.config == req.runtime.config


def test_other_request_fields_unchanged():
    req = _capture()
    out = req.override(state={'messages': [], 'note': 'new'})
    assert out.tool_call == req.tool_call
    assert out.tool is req.tool


def test_override_tool_call_only_request_level():
    req = _capture()
    out = req.override(tool_call={**req.tool_call, 'args': {'a': 1}})
    assert out.tool_call['args'] == {'a': 1}
    assert out.state is req.state
    assert out.runtime.state is req.runtime.state
    assert out.runtime.state == req.state
    assert req.tool_call['args'] == {}


def test_state_override_then_tool_call_override_keeps_state():
    req = _capture()
    new = {'messages': [], 'note': 'new'}
    out = req.override(state=new).override(tool_call={**req.tool_call, 'args': {'a': 1}})
    assert out.state is new
    assert out.runtime.state is new


def test_tool_call_override_then_state_override():
    req = _capture()
    new = {'messages': [], 'note': 'new'}
    out = req.override(tool_call={**req.tool_call, 'args': {'a': 1}}).override(state=new)
    assert out.state is new
    assert out.runtime.state is new
    assert out.tool_call['args'] == {'a': 1}


def test_same_call_tool_call_and_state():
    req = _capture()
    new = {'messages': [], 'note': 'new'}
    out = req.override(tool_call={**req.tool_call, 'args': {'a': 1}}, state=new)
    assert out.state is new
    assert out.runtime.state is new
    assert out.tool_call['args'] == {'a': 1}


def test_chained_state_overrides_request_level():
    req = _capture()
    a = {'messages': [], 'note': 'a'}
    b = {'messages': [], 'note': 'b'}
    out = req.override(state=a).override(state=b)
    assert out.state is b
    assert out.runtime.state is b
    mid = req.override(state=a)
    assert mid.state is a and mid.runtime.state is a


def test_state_then_empty_state_chain():
    req = _capture()
    a = {'messages': [], 'note': 'a'}
    out = req.override(state=a).override(state={})
    assert out.state == {}
    assert out.runtime.state == {}


def test_state_override_then_runtime_override_keeps_state_unified():
    req = _capture()
    a = {'messages': [], 'note': 'a'}
    other_rt = dataclasses.replace(req.runtime, state={'messages': [], 'note': 'rt'})
    out = req.override(state=a).override(runtime=other_rt)
    assert out.state is a
    assert out.runtime.state is a
    assert other_rt.state['note'] == 'rt'


def test_runtime_override_then_state_override():
    req = _capture()
    a = {'messages': [], 'note': 'a'}
    other_rt = dataclasses.replace(req.runtime, state={'messages': [], 'note': 'rt'})
    out = req.override(runtime=other_rt).override(state=a)
    assert out.state is a
    assert out.runtime.state is a
    assert other_rt.state['note'] == 'rt'


@pytest.mark.parametrize('order', ['state_first', 'runtime_first'])
def test_state_wins_over_runtime_state_same_call(order):
    req = _capture()
    a = {'messages': [], 'note': 'a'}
    rt_state = {'messages': [], 'note': 'rt'}
    other_rt = dataclasses.replace(req.runtime, state=rt_state, tool_call_id='other_id')
    if order == 'state_first':
        out = req.override(state=a, runtime=other_rt)
    else:
        out = req.override(runtime=other_rt, state=a)
    assert out.state is a
    assert out.runtime.state is a
    assert out.runtime.tool_call_id == 'other_id'
    _other_fields_equal(other_rt, out.runtime)
    # passed-in runtime untouched
    assert other_rt.state is rt_state
    assert other_rt.state['note'] == 'rt'


def test_state_wins_over_runtime_with_empty_state():
    req = _capture()
    other_rt = dataclasses.replace(req.runtime, state={'messages': [], 'note': 'rt'})
    out = req.override(state={}, runtime=other_rt)
    assert out.state == {}
    assert out.runtime.state == {}


def test_state_override_with_runtime_none_hand_built():
    st = {'messages': [], 'note': 'old'}
    req = ToolCallRequest(tool_call=_call('probe'), tool=None, state=st, runtime=None)
    new = {'messages': [], 'note': 'new'}
    out = req.override(state=new)
    assert out.state is new
    assert out.runtime is None
    assert req.state is st
    assert req.runtime is None


def test_state_override_with_placeholder_runtime():
    placeholder = SimpleNamespace(marker=1)
    st = {'note': 'old'}
    req = ToolCallRequest(tool_call=_call('probe'), tool=None, state=st, runtime=placeholder)
    new = {'note': 'new'}
    out = req.override(state=new)
    assert out.state is new
    assert out.runtime is placeholder
    assert vars(placeholder) == {'marker': 1}
    assert req.state is st


@pytest.mark.parametrize('new', [{}, [], NoteModel(messages=[])])
def test_placeholder_runtime_with_various_states(new):
    placeholder = object()
    req = ToolCallRequest(tool_call=_call('probe'), tool=None, state={'a': 1}, runtime=placeholder)
    out = req.override(state=new)
    assert out.state is new
    assert out.runtime is placeholder


def test_none_runtime_tool_call_override_only():
    st = {'a': 1}
    req = ToolCallRequest(tool_call=_call('probe'), tool=None, state=st, runtime=None)
    out = req.override(tool_call=_call('probe', 'z'))
    assert out.state is st
    assert out.runtime is None


# ---------------------------------------------------------------- tool-level kinds


def _run_with_override(new_state, async_mode=False):
    if async_mode:

        async def wrap(request, execute):
            return await execute(request.override(state=new_state))

        node = ToolNode([probe], awrap_tool_call=wrap)
        _arun(node, [_call('probe')], {'note': 'old'})
    else:

        def wrap(request, execute):
            return execute(request.override(state=new_state))

        node = ToolNode([probe], wrap_tool_call=wrap)
        _run(node, [_call('probe')], {'note': 'old'})


def _kinds():
    return [
        lambda: {'messages': [], 'note': 'new'},
        lambda: {},
        lambda: [],
        lambda: [HumanMessage('hello')],
        lambda: NoteModel(messages=[], note='m'),
    ]


@pytest.mark.parametrize('make', _kinds())
@pytest.mark.parametrize('async_mode', [False, True])
def test_tool_sees_override_via_both_channels(make, async_mode):
    new = make()
    _run_with_override(new, async_mode)
    assert len(SEEN) == 1
    injected, rt_state = SEEN[0]
    assert injected == new
    assert rt_state == new
    assert type(injected) is type(new)
    assert type(rt_state) is type(new)


@pytest.mark.parametrize('async_mode', [False, True])
def test_override_empty_dict_not_ignored(async_mode):
    _run_with_override({}, async_mode)
    injected, rt_state = SEEN[0]
    assert injected == {}
    assert rt_state == {}


def test_override_with_list_initial_state_input():
    new = [HumanMessage('new')]

    def wrap(request, execute):
        return execute(request.override(state=new))

    node = ToolNode([probe], wrap_tool_call=wrap)
    node.invoke([AIMessage('', tool_calls=[_call('probe')])], _config())
    injected, rt_state = SEEN[0]
    assert injected == new
    assert rt_state == new


def test_original_list_input_state_seen_without_override():
    node = ToolNode([probe], wrap_tool_call=lambda r, e: e(r))
    node.invoke([AIMessage('', tool_calls=[_call('probe')])], _config())
    injected, rt_state = SEEN[0]
    assert isinstance(rt_state, list)
    assert injected == rt_state


def test_override_with_basemodel_input_state():
    def wrap(request, execute):
        new = request.state.model_copy(update={'note': 'new'})
        return execute(request.override(state=new))

    node = ToolNode([read_note], wrap_tool_call=wrap)
    state = NoteModel(messages=[AIMessage('', tool_calls=[_call('read_note')])], note='old')
    result = node.invoke(state, _config())
    assert _tool_messages(result)[-1].content == 'new / new'


def test_override_state_with_other_override_chain_tool_level():
    def wrap(request, execute):
        r = request.override(tool_call={**request.tool_call, 'args': {'text': 'a'}})
        r = r.override(state={**request.state, 'note': 'mid'})
        r = r.override(tool_call={**r.tool_call, 'args': {'text': 'b'}})
        return execute(r)

    node = ToolNode([echo], wrap_tool_call=wrap)
    result = _run(node, [_call('echo', text='orig')], {'note': 'old'})
    assert _tool_messages(result)[-1].content == 'b | mid | mid'


def test_state_and_runtime_override_together_at_tool_level():
    def wrap(request, execute):
        rt = dataclasses.replace(request.runtime, state={'messages': [], 'note': 'rt'})
        return execute(request.override(runtime=rt, state={**request.state, 'note': 'new'}))

    node = ToolNode([read_note], wrap_tool_call=wrap)
    result = _run(node, [_call('read_note')], {'note': 'old'})
    assert _tool_messages(result)[-1].content == 'new / new'


# ---------------------------------------------------------------- isolation


def test_multiple_execute_calls_each_see_own_state():
    def wrap(request, execute):
        first = execute(request.override(state={**request.state, 'note': 'one'}))
        second = execute(request.override(state={**request.state, 'note': 'two'}))
        third = execute(request)
        return execute(
            request.override(state={**request.state, 'note': first.content + '|' + second.content + '|' + third.content})
        )

    node = ToolNode([read_note], wrap_tool_call=wrap)
    result = _run(node, [_call('read_note')], {'note': 'old'})
    content = _tool_messages(result)[-1].content
    first, second, third = 'one / one', 'two / two', 'old / old'
    expected_note = f'{first}|{second}|{third}'
    assert content == f'{expected_note} / {expected_note}'


def test_parallel_calls_only_overridden_one_changes():
    def wrap(request, execute):
        if request.tool_call['id'] == 'c1':
            return execute(request.override(state={**request.state, 'note': 'new'}))
        return execute(request)

    node = ToolNode([read_note], wrap_tool_call=wrap)
    result = _run(
        node,
        [_call('read_note', 'c1'), _call('read_note', 'c2')],
        {'note': 'old'},
    )
    by_id = {m.tool_call_id: m.content for m in _tool_messages(result)}
    assert by_id == {'c1': 'new / new', 'c2': 'old / old'}


def test_parallel_calls_each_get_own_override():
    def wrap(request, execute):
        note = 'n-' + request.tool_call['id']
        return execute(request.override(state={**request.state, 'note': note}))

    node = ToolNode([read_note], wrap_tool_call=wrap)
    result = _run(
        node,
        [_call('read_note', 'c1'), _call('read_note', 'c2'), _call('read_note', 'c3')],
        {'note': 'old'},
    )
    by_id = {m.tool_call_id: m.content for m in _tool_messages(result)}
    assert by_id == {
        'c1': 'n-c1 / n-c1',
        'c2': 'n-c2 / n-c2',
        'c3': 'n-c3 / n-c3',
    }


def test_parallel_calls_async():
    async def wrap(request, execute):
        note = 'n-' + request.tool_call['id']
        return await execute(request.override(state={**request.state, 'note': note}))

    node = ToolNode([read_note], awrap_tool_call=wrap)
    result = _arun(
        node,
        [_call('read_note', 'c1'), _call('read_note', 'c2')],
        {'note': 'old'},
    )
    by_id = {m.tool_call_id: m.content for m in _tool_messages(result)}
    assert by_id == {'c1': 'n-c1 / n-c1', 'c2': 'n-c2 / n-c2'}


def test_original_request_unchanged_after_wrapper_run():
    seen = {}

    def wrap(request, execute):
        new = request.override(state={**request.state, 'note': 'new'})
        out = execute(new)
        seen['orig_state_note'] = request.state['note']
        seen['orig_rt_note'] = request.runtime.state['note']
        seen['new_state_note'] = new.state['note']
        seen['new_rt_note'] = new.runtime.state['note']
        return out

    node = ToolNode([read_note], wrap_tool_call=wrap)
    _run(node, [_call('read_note')], {'note': 'old'})
    assert seen == {
        'orig_state_note': 'old',
        'orig_rt_note': 'old',
        'new_state_note': 'new',
        'new_rt_note': 'new',
    }


def test_runtime_other_fields_preserved_inside_wrapper():
    seen = {}

    def wrap(request, execute):
        new = request.override(state={**request.state, 'note': 'new'})
        for name in ('tool_call_id', 'config', 'context', 'store', 'stream_writer'):
            if hasattr(request.runtime, name):
                a, b = getattr(request.runtime, name), getattr(new.runtime, name)
                seen[name] = a is b or a == b
        return execute(new)

    node = ToolNode([read_note], wrap_tool_call=wrap)
    _run(node, [_call('read_note')], {'note': 'old'})
    assert seen
    assert all(seen.values()), seen


def test_runtime_tool_call_id_matches_in_tool():
    ids = []

    @tool
    def who(runtime: ToolRuntime) -> str:
        '''Report id.'''
        ids.append(runtime.tool_call_id)
        return 'x'

    def wrap(request, execute):
        return execute(request.override(state={**request.state, 'note': 'new'}))

    node = ToolNode([who], wrap_tool_call=wrap)
    _run(node, [_call('who', 'abc')], {'note': 'old'})
    assert ids == ['abc']
