import dataclasses
import importlib
import importlib.util
import sys
from contextvars import ContextVar
from types import ModuleType
from typing import Annotated, Any, Callable

from langchain_core.runnables import Runnable
from langchain_core.runnables.config import ensure_config
from langchain_core.tools import tool


def _install_core_stand_ins():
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
        'langgraph._internal._constants': {'CONF': 'configurable', 'CONFIG_KEY_READ': '__pregel_read'},
        'langgraph._internal._runnable': {'RunnableCallable': RunnableCallable},
        'langgraph.errors': {},
        'langgraph.graph': {},
        'langgraph.graph.message': {'REMOVE_ALL_MESSAGES': '__remove_all__'},
        'langgraph.pregel': {},
        'langgraph.pregel._tools': {'_tool_call_writer': ContextVar('_tool_call_writer', default=None)},
        'langgraph.runtime': {},
        'langgraph.store': {},
        'langgraph.store.base': {},
        'langgraph.types': {'Command': Command, 'StreamWriter': Callable[[Any], None]},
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

from langgraph.prebuilt.tool_node import InjectedState, ToolCallRequest, ToolRuntime  # noqa: E402


@tool
def read_note(note: Annotated[str, InjectedState('note')], runtime: ToolRuntime) -> str:
    '''Read the note.'''
    return note


def _make_runtime(state):
    values = {}
    for f in dataclasses.fields(ToolRuntime):
        if not f.init:
            continue
        if f.name == 'state':
            values[f.name] = state
        elif f.name == 'tool_call_id':
            values[f.name] = 'call_1'
        elif f.name == 'config':
            values[f.name] = {'configurable': {}}
        else:
            values[f.name] = object()
    return ToolRuntime(**values)


def test_s2_state_wins_over_passed_runtime_when_state_is_current_object():
    state = {'note': 'old'}
    request = ToolCallRequest(
        tool_call={'name': 'read_note', 'args': {}, 'id': 'call_1', 'type': 'tool_call'},
        tool=read_note,
        state=state,
        runtime=_make_runtime(state),
    )
    other = _make_runtime({'note': 'stale'})
    new = request.override(state=request.state, runtime=other)
    assert new.state == {'note': 'old'}
    assert new.runtime.state == {'note': 'old'}
    assert new.runtime.context is other.context
    assert other.state == {'note': 'stale'}
