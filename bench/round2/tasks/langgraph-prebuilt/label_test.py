import asyncio
import importlib
import importlib.util
import sys
from contextvars import ContextVar
from dataclasses import replace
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

    # Parents come before their submodules.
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

    # The package's __init__ also loads the agent builder, which needs the core.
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


class ModelState(BaseModel):
    messages: list
    note: str


class Note(BaseModel):
    note: str


class FakeStore:
    '''The little of a store that these tests need.'''

    def __init__(self, **items):
        self.items = items

    def get(self, key):
        return self.items[key]


@tool
def read_note(note: Annotated[str, InjectedState('note')], runtime: ToolRuntime) -> str:
    '''Read the note from both places.'''
    state = runtime.state
    other = state['note'] if isinstance(state, dict) else state.note
    return f'{note}/{other}'


@tool
async def aread_note(
    note: Annotated[str, InjectedState('note')], runtime: ToolRuntime
) -> str:
    '''Read the note from both places.'''
    return f"{note}/{runtime.state['note']}"


@tool
def say(
    word: str, note: Annotated[str, InjectedState('note')], runtime: ToolRuntime
) -> str:
    '''Say a word and the note.'''
    return f"{word}/{note}/{runtime.state['note']}"


def make_call(name='read_note', args=None, id_='call_1'):
    return {'name': name, 'args': args or {}, 'id': id_, 'type': 'tool_call'}


def make_node(tools, change, is_async):
    if is_async:

        async def awrap(request, execute):
            return await execute(change(request))

        return ToolNode(tools, awrap_tool_call=awrap)

    def wrap(request, execute):
        return execute(change(request))

    return ToolNode(tools, wrap_tool_call=wrap)


def run(node, calls, is_async=False, schema=dict, store=None):
    runtime = SimpleNamespace(
        context=None,
        store=store,
        stream_writer=lambda _: None,
        execution_info=None,
        server_info=None,
    )
    config = {'configurable': {'__pregel_runtime': runtime}}
    data = schema(messages=[AIMessage('', tool_calls=calls)], note='old')
    if is_async:
        result = asyncio.run(node.ainvoke(data, config))
    else:
        result = node.invoke(data, config)
    return {m.tool_call_id: m.content for m in result['messages']}


def set_note(request, note='new'):
    return request.override(state={**request.state, 'note': note})


def make_runtime(state, id_='call_1'):
    return ToolRuntime(
        state=state,
        tool_call_id=id_,
        config={'configurable': {'k': id_}},
        context=object(),
        store=FakeStore(),
        stream_writer=lambda _: None,
        tools=[read_note],
        execution_info=object(),
        server_info=object(),
    )


def make_request(state, runtime='default'):
    if isinstance(runtime, str):
        runtime = make_runtime(state)
    return ToolCallRequest(
        tool_call=make_call(), tool=read_note, state=state, runtime=runtime
    )


OTHER_FIELDS = [
    'tool_call_id',
    'config',
    'context',
    'store',
    'stream_writer',
    'tools',
    'execution_info',
    'server_info',
]

both_modes = pytest.mark.parametrize('is_async', [False, True], ids=['sync', 'async'])


# --- s1: one state everywhere ---


@pytest.mark.parametrize(
    'new_state',
    [{'note': 'new'}, [HumanMessage('new')], Note(note='new'), {}, []],
    ids=['dict', 'list', 'model', 'empty_dict', 'empty_list'],
)
def test_s1_request_and_runtime_state_match(new_state):
    new = make_request({'note': 'old'}).override(state=new_state)
    assert new.state == new_state
    assert new.runtime.state == new_state


@both_modes
def test_s1_tool_gets_dict_state(is_async):
    node = make_node([read_note], set_note, is_async)
    assert run(node, [make_call()], is_async) == {'call_1': 'new/new'}


def test_s1_async_tool_gets_dict_state():
    node = make_node([aread_note], set_note, True)
    out = run(node, [make_call('aread_note')], True)
    assert out == {'call_1': 'new/new'}


@both_modes
def test_s1_tool_gets_model_state(is_async):
    def change(request):
        return request.override(state=request.state.model_copy(update={'note': 'new'}))

    node = make_node([read_note], change, is_async)
    out = run(node, [make_call()], is_async, schema=ModelState)
    assert out == {'call_1': 'new/new'}


@both_modes
@pytest.mark.parametrize(
    'new_state',
    [[HumanMessage('new')], {}, []],
    ids=['list', 'empty_dict', 'empty_list'],
)
def test_s1_tool_runtime_gets_list_or_empty_state(new_state, is_async):
    seen = []

    @tool
    def record(runtime: ToolRuntime) -> str:
        '''Record the state.'''
        seen.append(runtime.state)
        return 'ok'

    node = make_node([record], lambda r: r.override(state=new_state), is_async)
    run(node, [make_call('record')], is_async)
    assert seen == [new_state]


# --- s2: combined and chained overrides ---


@both_modes
def test_s2_state_with_tool_call(is_async):
    def change(request):
        return request.override(
            tool_call={**request.tool_call, 'args': {'word': 'bye'}},
            state={**request.state, 'note': 'new'},
        )

    node = make_node([say], change, is_async)
    out = run(node, [make_call('say', {'word': 'hi'})], is_async)
    assert out == {'call_1': 'bye/new/new'}


@both_modes
def test_s2_state_wins_over_passed_runtime(is_async):
    def change(request):
        stale = replace(request.runtime, state={**request.state, 'note': 'stale'})
        return request.override(
            state={**request.state, 'note': 'new'}, runtime=stale
        )

    node = make_node([read_note], change, is_async)
    assert run(node, [make_call()], is_async) == {'call_1': 'new/new'}


def test_s2_rest_of_passed_runtime_is_used():
    passed = make_runtime({'note': 'stale'}, id_='other')
    new = make_request({'note': 'old'}).override(state={'note': 'new'}, runtime=passed)
    assert new.state == {'note': 'new'}
    assert new.runtime.state == {'note': 'new'}
    for name in OTHER_FIELDS:
        assert getattr(new.runtime, name) == getattr(passed, name), name


def test_s2_state_then_tool_call():
    call = make_call(args={'x': 1})
    new = make_request({'note': 'old'}).override(state={'note': 'new'})
    new = new.override(tool_call=call)
    assert new.tool_call == call
    assert new.state == new.runtime.state == {'note': 'new'}


def test_s2_tool_call_then_state():
    call = make_call(args={'x': 1})
    new = make_request({'note': 'old'}).override(tool_call=call)
    new = new.override(state={'note': 'new'})
    assert new.tool_call == call
    assert new.state == new.runtime.state == {'note': 'new'}


def test_s2_last_state_wins():
    first = make_request({'note': 'old'}).override(state={'note': 'a'})
    second = first.override(state={'note': 'b'})
    assert second.state == second.runtime.state == {'note': 'b'}
    assert first.state == first.runtime.state == {'note': 'a'}


# --- s3: the rest of the runtime is kept ---


@pytest.mark.parametrize('name', OTHER_FIELDS)
def test_s3_other_runtime_fields_kept(name):
    request = make_request({'note': 'old'})
    before = getattr(request.runtime, name)
    new = request.override(state={'note': 'new'})
    assert isinstance(new.runtime, ToolRuntime)
    assert getattr(new.runtime, name) == before


@both_modes
def test_s3_tool_still_gets_id_and_store(is_async):
    seen = []

    @tool
    def record(runtime: ToolRuntime) -> str:
        '''Record parts of the runtime.'''
        seen.append((runtime.tool_call_id, runtime.store.get('key')))
        return 'ok'

    node = make_node([record], set_note, is_async)
    run(node, [make_call('record', id_='abc')], is_async, store=FakeStore(key=1))
    assert seen == [('abc', 1)]


# --- s4: nothing existing is modified ---


def test_s4_original_request_unchanged():
    state = {'note': 'old'}
    request = make_request(state)
    runtime = request.runtime
    new = request.override(state={'note': 'new'})
    assert new is not request
    assert request.runtime is runtime
    assert request.state == {'note': 'old'}
    assert runtime.state == {'note': 'old'}
    assert state == {'note': 'old'}


def test_s4_passed_runtime_unchanged():
    passed = make_runtime({'note': 'stale'})
    request = make_request({'note': 'old'})
    request.override(state={'note': 'new'}, runtime=passed)
    assert passed.state == {'note': 'stale'}
    assert request.runtime.state == {'note': 'old'}


@both_modes
def test_s4_other_tool_calls_keep_their_state(is_async):
    def change(request):
        if request.tool_call['id'] == 'b':
            return set_note(request)
        return request

    node = make_node([read_note], change, is_async)
    calls = [make_call(id_=i) for i in ('a', 'b', 'c')]
    out = run(node, calls, is_async)
    assert out == {'a': 'old/old', 'b': 'new/new', 'c': 'old/old'}


def test_s4_each_execute_call_sees_its_own_state_sync():
    seen = []

    def wrap(request, execute):
        for req in (set_note(request, 'one'), set_note(request, 'two'), request):
            result = execute(req)
            seen.append(result.content)
        return result

    run(ToolNode([read_note], wrap_tool_call=wrap), [make_call()])
    assert seen == ['one/one', 'two/two', 'old/old']


def test_s4_each_execute_call_sees_its_own_state_async():
    seen = []

    async def awrap(request, execute):
        for req in (set_note(request, 'one'), set_note(request, 'two'), request):
            result = await execute(req)
            seen.append(result.content)
        return result

    run(ToolNode([read_note], awrap_tool_call=awrap), [make_call()], True)
    assert seen == ['one/one', 'two/two', 'old/old']


# --- s5: overriding only the tool call ---


def test_s5_tool_call_override_keeps_both_states():
    request = make_request({'note': 'a'}, runtime=make_runtime({'note': 'b'}))
    call = make_call(args={'x': 1})
    new = request.override(tool_call=call)
    assert new.tool_call == call
    assert new.state == {'note': 'a'}
    assert new.runtime.state == {'note': 'b'}


@both_modes
def test_s5_tool_gets_graph_state_after_tool_call_override(is_async):
    def change(request):
        return request.override(
            tool_call={**request.tool_call, 'args': {'word': 'bye'}}
        )

    node = make_node([say], change, is_async)
    out = run(node, [make_call('say', {'word': 'hi'})], is_async)
    assert out == {'call_1': 'bye/old/old'}


# --- s6: no real runtime ---


@pytest.mark.parametrize('new_state', [{'note': 'new'}, []], ids=['dict', 'empty_list'])
def test_s6_none_runtime(new_state):
    new = make_request({'note': 'old'}, runtime=None).override(state=new_state)
    assert new.state == new_state
    assert new.runtime is None


def test_s6_placeholder_runtime():
    class Placeholder:
        def __init__(self):
            self.state = {'note': 'mine'}

    placeholder = Placeholder()
    request = make_request({'note': 'old'}, runtime=placeholder)
    new = request.override(state={'note': 'new'})
    assert new.state == {'note': 'new'}
    assert new.runtime is placeholder
    assert placeholder.state == {'note': 'mine'}
