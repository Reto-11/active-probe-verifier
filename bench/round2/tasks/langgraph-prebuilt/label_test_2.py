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


RECORD = []


@pytest.fixture(autouse=True)
def _clear_record():
    RECORD.clear()
    yield
    RECORD.clear()


class NoteState(BaseModel):
    messages: list = []
    note: str = ''


CTX = SimpleNamespace(kind='context')
STORE = SimpleNamespace(kind='store')


@tool
def read_note(note: Annotated[str, InjectedState('note')], runtime: ToolRuntime) -> str:
    '''Read the note.'''
    return note + ' / ' + runtime.state['note']


@tool
def record_state(state: Annotated[Any, InjectedState()], runtime: ToolRuntime) -> str:
    '''Record the state the tool sees.'''
    RECORD.append({'injected': state, 'runtime_state': runtime.state,
                   'id': runtime.tool_call_id, 'context': runtime.context})
    return 'ok'


@tool
def record_messages(messages: Annotated[Any, InjectedState('messages')], runtime: ToolRuntime) -> str:
    '''Record the messages the tool sees.'''
    RECORD.append({'injected': messages, 'runtime_state': runtime.state,
                   'id': runtime.tool_call_id})
    return 'ok'


@tool
def record_tagged(tag: str, state: Annotated[Any, InjectedState()], runtime: ToolRuntime) -> str:
    '''Record the tag and the state the tool sees.'''
    RECORD.append({'tag': tag, 'injected': state, 'runtime_state': runtime.state,
                   'id': runtime.tool_call_id})
    return 'ok'


class _Sentinel:
    def __init__(self, name):
        self.name = name


_AUTO = object()


def _init_fields():
    return [f.name for f in dataclasses.fields(ToolRuntime) if f.init]


def _make_runtime(state, call_id='call_1'):
    values = {}
    for name in _init_fields():
        if name == 'state':
            values[name] = state
        elif name == 'tool_call_id':
            values[name] = call_id
        elif name == 'config':
            values[name] = {'configurable': {}}
        else:
            values[name] = _Sentinel(name)
    return ToolRuntime(**values)


def _call(name='record_state', call_id='call_1', args=None):
    return {'name': name, 'args': dict(args or {}), 'id': call_id, 'type': 'tool_call'}


def _request(state, runtime=_AUTO, tool_call=None):
    if runtime is _AUTO:
        runtime = _make_runtime(state)
    return ToolCallRequest(tool_call=tool_call or _call(), tool=record_state,
                           state=state, runtime=runtime)


def _assert_same_except_state(a, b):
    for name in _init_fields():
        if name == 'state':
            continue
        assert getattr(a, name) is getattr(b, name), name


def _with_note(state, note):
    return {**state, 'note': note}


def _config():
    runtime = SimpleNamespace(
        context=CTX,
        store=STORE,
        stream_writer=lambda _: None,
        execution_info=None,
        server_info=None,
    )
    return {'configurable': {'__pregel_runtime': runtime}}


def _run(tools, inp, transform, use_async):
    if use_async:
        async def awrap(request, execute):
            result = None
            for new_request in transform(request):
                result = await execute(new_request)
            return result

        node = ToolNode(tools, awrap_tool_call=awrap)
        return asyncio.run(node.ainvoke(inp, _config()))

    def wrap(request, execute):
        result = None
        for new_request in transform(request):
            result = execute(new_request)
        return result

    node = ToolNode(tools, wrap_tool_call=wrap)
    return node.invoke(inp, _config())


def _dict_input(*calls, note='old'):
    return {'messages': [AIMessage('', tool_calls=list(calls))], 'note': note}


ASYNC = pytest.mark.parametrize('use_async', [False, True], ids=['sync', 'async'])

STATE_FACTORIES = [
    pytest.param(lambda: {'note': 'new', 'messages': []}, id='dict'),
    pytest.param(dict, id='empty_dict'),
    pytest.param(lambda: [HumanMessage('replaced')], id='list'),
    pytest.param(list, id='empty_list'),
    pytest.param(lambda: NoteState(note='new'), id='model'),
]


# S1

@pytest.mark.parametrize('make_state', STATE_FACTORIES)
def test_s1_override_state_sets_request_and_runtime_state(make_state):
    request = _request({'note': 'old', 'messages': []})
    new_state = make_state()
    new = request.override(state=new_state)
    assert new.state == new_state
    assert type(new.state) is type(new_state)
    assert isinstance(new.runtime, ToolRuntime)
    assert new.runtime.state == new_state
    assert type(new.runtime.state) is type(new_state)


@pytest.mark.parametrize('original,replacement', [
    pytest.param([HumanMessage('a')], [], id='list_to_empty'),
    pytest.param([HumanMessage('a')], [HumanMessage('b')], id='list_to_list'),
    pytest.param(NoteState(note='old'), NoteState(note='new'), id='model_to_model'),
    pytest.param({'note': 'old'}, {}, id='dict_to_empty'),
])
def test_s1_override_state_same_kind(original, replacement):
    request = _request(original)
    new = request.override(state=replacement)
    assert new.state == replacement
    assert new.runtime.state == replacement


@ASYNC
def test_s1_node_dict_state_reaches_both(use_async):
    result = _run([read_note], _dict_input(_call('read_note')),
                  lambda r: [r.override(state=_with_note(r.state, 'new'))], use_async)
    assert result['messages'][-1].content == 'new / new'


@ASYNC
def test_s1_node_empty_dict_state(use_async):
    _run([record_state], _dict_input(_call()), lambda r: [r.override(state={})], use_async)
    assert len(RECORD) == 1
    assert RECORD[0]['injected'] == {}
    assert RECORD[0]['runtime_state'] == {}


@ASYNC
@pytest.mark.parametrize('make_list', [
    pytest.param(lambda: [HumanMessage('replaced')], id='list'),
    pytest.param(list, id='empty_list'),
])
def test_s1_node_list_state(use_async, make_list):
    new_state = make_list()
    inp = [AIMessage('', tool_calls=[_call('record_messages')])]
    _run([record_messages], inp, lambda r: [r.override(state=new_state)], use_async)
    assert len(RECORD) == 1
    assert RECORD[0]['injected'] == new_state
    assert RECORD[0]['runtime_state'] == new_state


@ASYNC
def test_s1_node_model_state(use_async):
    inp = NoteState(messages=[AIMessage('', tool_calls=[_call()])], note='old')
    new_state = NoteState(messages=[], note='new')
    _run([record_state], inp, lambda r: [r.override(state=new_state)], use_async)
    assert len(RECORD) == 1
    assert RECORD[0]['injected'].note == 'new'
    assert RECORD[0]['runtime_state'].note == 'new'
    assert RECORD[0]['runtime_state'] == new_state


# S2

def test_s2_state_with_tool_call_in_one_call():
    request = _request({'note': 'old'})
    tc = _call(args={'x': 1})
    new = request.override(state={'note': 'new'}, tool_call=tc)
    assert new.tool_call == tc
    assert new.state == {'note': 'new'}
    assert new.runtime.state == {'note': 'new'}


CHAINS = [
    pytest.param(lambda r, tc: r.override(state={'note': 'new'}).override(tool_call=tc), id='state_then_call'),
    pytest.param(lambda r, tc: r.override(tool_call=tc).override(state={'note': 'new'}), id='call_then_state'),
    pytest.param(lambda r, tc: r.override(state={'note': 'mid'}).override(state={'note': 'new'}), id='state_twice'),
    pytest.param(lambda r, tc: r.override(state={'note': 'new'}).override(tool_call=tc).override(tool_call=tc), id='state_then_calls'),
]


@pytest.mark.parametrize('chain', CHAINS)
def test_s2_chained_overrides(chain):
    request = _request({'note': 'old'})
    new = chain(request, _call(args={'x': 2}))
    assert new.state == {'note': 'new'}
    assert new.runtime.state == {'note': 'new'}


def test_s2_state_wins_over_passed_runtime_state():
    request = _request({'note': 'old'})
    other = _make_runtime({'note': 'stale'}, call_id='call_1')
    new = request.override(state={'note': 'new'}, runtime=other)
    assert new.state == {'note': 'new'}
    assert new.runtime.state == {'note': 'new'}
    _assert_same_except_state(new.runtime, other)


def test_s2_state_and_runtime_on_request_without_runtime():
    request = _request({'note': 'old'}, runtime=None)
    other = _make_runtime({'note': 'stale'})
    new = request.override(state={}, runtime=other)
    assert new.state == {}
    assert new.runtime.state == {}
    _assert_same_except_state(new.runtime, other)


def test_s2_runtime_then_state_chain():
    request = _request({'note': 'old'})
    other = _make_runtime({'note': 'stale'})
    new = request.override(runtime=other).override(state={'note': 'new'})
    assert new.state == {'note': 'new'}
    assert new.runtime.state == {'note': 'new'}
    _assert_same_except_state(new.runtime, other)


NODE_CHAINS = [
    pytest.param(lambda r: r.override(state=_with_note(r.state, 'new')).override(tool_call={**r.tool_call, 'args': {'tag': 'b'}}), 'b', id='state_then_call'),
    pytest.param(lambda r: r.override(tool_call={**r.tool_call, 'args': {'tag': 'b'}}).override(state=_with_note(r.state, 'new')), 'b', id='call_then_state'),
    pytest.param(lambda r: r.override(state=_with_note(r.state, 'new'), tool_call={**r.tool_call, 'args': {'tag': 'b'}}), 'b', id='together'),
    pytest.param(lambda r: r.override(state=_with_note(r.state, 'mid')).override(state=_with_note(r.state, 'new')), 'a', id='state_twice'),
]


@ASYNC
@pytest.mark.parametrize('chain,tag', NODE_CHAINS)
def test_s2_node_chained_overrides(use_async, chain, tag):
    _run([record_tagged], _dict_input(_call('record_tagged', args={'tag': 'a'})),
         lambda r: [chain(r)], use_async)
    assert len(RECORD) == 1
    assert RECORD[0]['tag'] == tag
    assert RECORD[0]['injected']['note'] == 'new'
    assert RECORD[0]['runtime_state']['note'] == 'new'


@ASYNC
def test_s2_node_state_and_runtime_together(use_async):
    captured = []

    def transform(r):
        other = dataclasses.replace(r.runtime, state={'note': 'stale', 'messages': []})
        new = r.override(state=_with_note(r.state, 'new'), runtime=other)
        captured.append((other, new))
        return [new]

    _run([record_state], _dict_input(_call()), transform, use_async)
    other, new = captured[0]
    assert RECORD[0]['injected']['note'] == 'new'
    assert RECORD[0]['runtime_state']['note'] == 'new'
    _assert_same_except_state(new.runtime, other)
    assert other.state['note'] == 'stale'


# S3

@pytest.mark.parametrize('make_state', STATE_FACTORIES)
def test_s3_other_runtime_fields_unchanged(make_state):
    request = _request({'note': 'old'})
    new = request.override(state=make_state())
    _assert_same_except_state(new.runtime, request.runtime)


def test_s3_other_fields_unchanged_with_tool_call_and_chain():
    request = _request({'note': 'old'})
    tc = _call(args={'x': 3})
    a = request.override(state={'note': 'a'}, tool_call=tc)
    b = a.override(tool_call=tc).override(state={'note': 'b'})
    _assert_same_except_state(a.runtime, request.runtime)
    _assert_same_except_state(b.runtime, request.runtime)


@ASYNC
def test_s3_node_runtime_fields_unchanged(use_async):
    captured = []

    def transform(r):
        new = r.override(state=_with_note(r.state, 'new'))
        captured.append((r.runtime, new.runtime))
        return [new]

    _run([record_state], _dict_input(_call(call_id='call_x')), transform, use_async)
    old_rt, new_rt = captured[0]
    _assert_same_except_state(new_rt, old_rt)
    assert RECORD[0]['id'] == 'call_x'
    assert RECORD[0]['context'] is CTX
    assert RECORD[0]['runtime_state']['note'] == 'new'


# S4

def test_s4_original_request_and_runtime_keep_state():
    state = {'note': 'old'}
    rt = _make_runtime(state)
    request = _request(state, runtime=rt)
    new = request.override(state={'note': 'new'})
    assert new is not request
    assert request.state is state
    assert state == {'note': 'old'}
    assert request.runtime is rt
    assert rt.state is state
    assert new.runtime.state == {'note': 'new'}


def test_s4_passed_runtime_keeps_state():
    request = _request({'note': 'old'})
    other_state = {'note': 'stale'}
    other = _make_runtime(other_state)
    new = request.override(state={'note': 'new'}, runtime=other)
    assert other.state is other_state
    assert other_state == {'note': 'stale'}
    assert request.runtime.state == {'note': 'old'}
    assert new.runtime.state == {'note': 'new'}


def test_s4_sibling_and_intermediate_requests_independent():
    request = _request({'note': 'old'})
    a = request.override(state={'note': 'a'})
    b = request.override(state={'note': 'b'})
    c = a.override(state={'note': 'c'})
    assert a.state == {'note': 'a'} and a.runtime.state == {'note': 'a'}
    assert b.state == {'note': 'b'} and b.runtime.state == {'note': 'b'}
    assert c.state == {'note': 'c'} and c.runtime.state == {'note': 'c'}
    assert request.state == {'note': 'old'} and request.runtime.state == {'note': 'old'}


@ASYNC
def test_s4_node_other_tool_call_sees_own_state(use_async):
    def transform(r):
        if r.tool_call['id'] == 'call_2':
            return [r.override(state=_with_note(r.state, 'new'))]
        return [r]

    _run([record_state], _dict_input(_call(call_id='call_1'), _call(call_id='call_2')),
         transform, use_async)
    by_id = {e['id']: e for e in RECORD}
    assert by_id['call_1']['injected']['note'] == 'old'
    assert by_id['call_1']['runtime_state']['note'] == 'old'
    assert by_id['call_2']['injected']['note'] == 'new'
    assert by_id['call_2']['runtime_state']['note'] == 'new'


SEQUENCES = [
    pytest.param(lambda r: [r.override(state=_with_note(r.state, 'a')), r], ['a', 'old'], id='override_then_original'),
    pytest.param(lambda r: [r, r.override(state=_with_note(r.state, 'b'))], ['old', 'b'], id='original_then_override'),
    pytest.param(lambda r: [r.override(state=_with_note(r.state, 'a')), r.override(state=_with_note(r.state, 'b'))], ['a', 'b'], id='two_overrides'),
]


@ASYNC
@pytest.mark.parametrize('transform,expected', SEQUENCES)
def test_s4_node_repeated_execute_sees_own_state(use_async, transform, expected):
    _run([record_state], _dict_input(_call()), transform, use_async)
    assert [e['injected']['note'] for e in RECORD] == expected
    assert [e['runtime_state']['note'] for e in RECORD] == expected


def test_s4_node_request_unchanged_after_execute_sync():
    seen = []

    def wrap(request, execute):
        rt = request.runtime
        execute(request.override(state=_with_note(request.state, 'new')))
        seen.append((request.state['note'], request.runtime is rt, rt.state['note']))
        return execute(request)

    ToolNode([record_state], wrap_tool_call=wrap).invoke(_dict_input(_call()), _config())
    assert seen == [('old', True, 'old')]
    assert [e['runtime_state']['note'] for e in RECORD] == ['new', 'old']
    assert [e['injected']['note'] for e in RECORD] == ['new', 'old']


def test_s4_node_request_unchanged_after_execute_async():
    seen = []

    async def awrap(request, execute):
        rt = request.runtime
        await execute(request.override(state=_with_note(request.state, 'new')))
        seen.append((request.state['note'], request.runtime is rt, rt.state['note']))
        return await execute(request)

    node = ToolNode([record_state], awrap_tool_call=awrap)
    asyncio.run(node.ainvoke(_dict_input(_call()), _config()))
    assert seen == [('old', True, 'old')]
    assert [e['runtime_state']['note'] for e in RECORD] == ['new', 'old']
    assert [e['injected']['note'] for e in RECORD] == ['new', 'old']


# S5

def test_s5_tool_call_override_keeps_states():
    request = _request({'note': 'old'})
    new = request.override(tool_call=_call(args={'x': 9}))
    assert new.state == {'note': 'old'}
    assert new.runtime.state == {'note': 'old'}
    assert request.state == {'note': 'old'}


def test_s5_tool_call_override_keeps_differing_states():
    rt = _make_runtime({'note': 'runtime'})
    request = _request({'note': 'request'}, runtime=rt)
    new = request.override(tool_call=_call(args={'x': 9}))
    assert new.state == {'note': 'request'}
    assert new.runtime.state == {'note': 'runtime'}


@ASYNC
def test_s5_node_tool_call_override_keeps_state(use_async):
    _run([record_tagged], _dict_input(_call('record_tagged', args={'tag': 'a'})),
         lambda r: [r.override(tool_call={**r.tool_call, 'args': {'tag': 'b'}})], use_async)
    assert RECORD[0]['tag'] == 'b'
    assert RECORD[0]['injected']['note'] == 'old'
    assert RECORD[0]['runtime_state']['note'] == 'old'


# S6

@pytest.mark.parametrize('make_state', STATE_FACTORIES)
def test_s6_runtime_none(make_state):
    request = _request({'note': 'old'}, runtime=None)
    new_state = make_state()
    new = request.override(state=new_state)
    assert new.state == new_state
    assert new.runtime is None


@pytest.mark.parametrize('make_placeholder', [
    pytest.param(object, id='object'),
    pytest.param(lambda: SimpleNamespace(state={'note': 'placeholder'}), id='namespace'),
    pytest.param(lambda: 'placeholder', id='string'),
])
def test_s6_placeholder_runtime(make_placeholder):
    placeholder = make_placeholder()
    request = _request({'note': 'old'}, runtime=placeholder)
    new = request.override(state={'note': 'new'})
    assert new.state == {'note': 'new'}
    assert new.runtime is placeholder
    if isinstance(placeholder, SimpleNamespace):
        assert placeholder.state == {'note': 'placeholder'}


def test_s6_none_and_placeholder_with_tool_call_and_chain():
    placeholder = SimpleNamespace(state={'note': 'placeholder'})
    tc = _call(args={'x': 1})
    for runtime in (None, placeholder):
        request = _request({'note': 'old'}, runtime=runtime)
        new = request.override(state={}, tool_call=tc).override(state={'note': 'last'})
        assert new.state == {'note': 'last'}
        assert new.tool_call == tc
        assert new.runtime is runtime
        assert request.state == {'note': 'old'}
    assert placeholder.state == {'note': 'placeholder'}
