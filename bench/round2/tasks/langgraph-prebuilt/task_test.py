import importlib
import importlib.util
import sys
from contextvars import ContextVar
from types import ModuleType, SimpleNamespace
from typing import Annotated, Any, Callable

from langchain_core.messages import AIMessage
from langchain_core.runnables import Runnable
from langchain_core.runnables.config import ensure_config
from langchain_core.tools import tool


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
    ToolNode,
    ToolRuntime,
)


@tool
def read_note(note: Annotated[str, InjectedState('note')], runtime: ToolRuntime) -> str:
    '''Read the note.'''
    return f"{note} / {runtime.state['note']}"


def test_overridden_state_reaches_tool_runtime():
    def wrap(request, execute):
        return execute(request.override(state={**request.state, 'note': 'new'}))

    node = ToolNode([read_note], wrap_tool_call=wrap)
    call = {'name': 'read_note', 'args': {}, 'id': 'call_1', 'type': 'tool_call'}
    runtime = SimpleNamespace(
        context=None,
        store=None,
        stream_writer=lambda _: None,
        execution_info=None,
        server_info=None,
    )
    result = node.invoke(
        {'messages': [AIMessage('', tool_calls=[call])], 'note': 'old'},
        {'configurable': {'__pregel_runtime': runtime}},
    )
    assert result['messages'][-1].content == 'new / new'
