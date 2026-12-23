import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import json
import sys
import types

import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter


def _get_llm_provider(model, *args, **kwargs):
    provider, _, name = model.rpartition('/')
    return name, provider or 'openai', None, None


class _StubModule(types.ModuleType):
    def __getattr__(self, name):
        if name == 'get_llm_provider':
            return _get_llm_provider
        if name[:1].isupper():
            value = type(name, (), {})
            setattr(self, name, value)
            return value
        raise AttributeError(name)


class _StubFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def __init__(self, roots):
        self.roots = roots

    def find_spec(self, fullname, path=None, target=None):
        if fullname.partition('.')[0] in self.roots:
            return importlib.machinery.ModuleSpec(fullname, self, is_package=True)
        return None

    def create_module(self, spec):
        return _StubModule(spec.name)

    def exec_module(self, module):
        pass


def _pop_modules(roots):
    names = [n for n in sys.modules if n.partition('.')[0] in roots]
    return {n: sys.modules.pop(n) for n in names}


@pytest.fixture
def litellm_stub():
    roots = {'litellm'}
    if importlib.util.find_spec('openai') is None:
        roots.add('openai')
    saved = _pop_modules(roots)
    finder = _StubFinder(roots)
    sys.meta_path.insert(0, finder)
    try:
        litellm = importlib.import_module('litellm')
        interface = importlib.import_module('litellm.anthropic_interface')
        messages = importlib.import_module('litellm.anthropic_interface.messages')
        litellm.anthropic = interface
        interface.messages = messages

        def fake(*args, **kwargs):
            return types.SimpleNamespace()

        async def afake(*args, **kwargs):
            return types.SimpleNamespace()

        for name in ('completion', 'completion_with_retries', 'embedding', 'image_generation', 'responses'):
            setattr(litellm, name, fake)
            setattr(litellm, 'a' + name, afake)
        for owner in (interface, messages):
            owner.create = fake
            owner.acreate = afake
        yield litellm
    finally:
        sys.meta_path.remove(finder)
        _pop_modules(roots)
        sys.modules.update(saved)


@pytest.fixture
def exporter(litellm_stub):
    from openinference.instrumentation.litellm import LiteLLMInstrumentor

    span_exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(span_exporter))
    instrumentor = LiteLLMInstrumentor()
    instrumentor.instrument(tracer_provider=provider, skip_dep_check=True)
    yield span_exporter
    instrumentor.uninstrument()


def test_s3_anthropic_none_valued_parameter_still_recorded(litellm_stub, exporter):
    litellm_stub.anthropic.messages.create(
        model='anthropic/claude-3-5-sonnet-20240620',
        messages=[{'role': 'user', 'content': 'Hello'}],
        max_tokens=16,
        temperature=0.5,
        top_k=None,
        api_key='sk-secret',
    )
    spans = exporter.get_finished_spans()
    assert len(spans) == 1
    recorded = json.loads(spans[0].attributes['llm.invocation_parameters'])
    assert recorded == {
        'model': 'anthropic/claude-3-5-sonnet-20240620',
        'max_tokens': 16,
        'temperature': 0.5,
        'top_k': None,
    }
