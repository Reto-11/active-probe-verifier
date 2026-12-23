import asyncio
import copy
import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import inspect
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
        calls = []

        def make(name, is_async):
            if is_async:
                async def afn(*args, **kwargs):
                    calls.append((name, args, kwargs))
                    return types.SimpleNamespace()
                return afn

            def fn(*args, **kwargs):
                calls.append((name, args, kwargs))
                return types.SimpleNamespace()
            return fn

        for name in ('completion', 'completion_with_retries', 'embedding', 'image_generation', 'responses'):
            setattr(litellm, name, make(name, False))
            setattr(litellm, 'a' + name, make('a' + name, True))
        for owner in (interface, messages):
            owner.create = make('messages.create', False)
            owner.acreate = make('messages.acreate', True)
        litellm._test_calls = calls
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


CHAT = {'model': 'gpt-3.5-turbo', 'messages': [{'role': 'user', 'content': 'Hello'}]}
EMB = {'model': 'text-embedding-ada-002', 'input': ['hello world']}
RESP = {'model': 'gpt-4o', 'input': 'hello'}
ANTH = {'model': 'claude-3-haiku', 'messages': [{'role': 'user', 'content': 'Hello'}], 'max_tokens': 16}

ENTRIES = {
    'completion': ('completion', 'completion', False, CHAT),
    'acompletion': ('acompletion', 'acompletion', True, CHAT),
    'completion_with_retries': ('completion_with_retries', 'completion_with_retries', False, CHAT),
    'embedding': ('embedding', 'embedding', False, EMB),
    'aembedding': ('aembedding', 'aembedding', True, EMB),
    'responses': ('responses', 'responses', False, RESP),
    'aresponses': ('aresponses', 'aresponses', True, RESP),
    'anthropic_create': ('anthropic.messages.create', 'messages.create', False, ANTH),
    'anthropic_acreate': ('anthropic.messages.acreate', 'messages.acreate', True, ANTH),
}

CRED_NAMES = [
    'api_key', 'client_secret', 'watsonx_token',
    'aws_access_key_id', 'aws_secret_access_key', 'aws_session_token', 'aws_web_identity_token',
    'azure_ad_token', 'azure_ad_token_provider',
    'vertex_credentials', 'vertex_ai_credentials',
    'headers', 'extra_headers',
]

INV_KEYS = ('llm.invocation_parameters', 'embedding.invocation_parameters')


def _secret_token_provider_fn():
    return 'SECRET-from-provider'


def _creds():
    return {
        'api_key': 'sk-SECRET-api-key',
        'client_secret': 'SECRET-client',
        'watsonx_token': 'SECRET-watsonx',
        'aws_access_key_id': 'AKIASECRETID',
        'aws_secret_access_key': 'SECRET-aws-key',
        'aws_session_token': 'SECRET-aws-session',
        'aws_web_identity_token': 'SECRET-web-identity',
        'azure_ad_token': 'SECRET-azure-ad',
        'azure_ad_token_provider': _secret_token_provider_fn,
        'vertex_credentials': '{"private_key": "SECRET-vertex-json"}',
        'vertex_ai_credentials': {'private_key': 'SECRET-vertex-ai'},
        'headers': {'Authorization': 'Bearer SECRET-headers'},
        'extra_headers': {'x-api-key': 'SECRET-extra-headers'},
    }


def _resolve(lit, path):
    obj = lit
    for part in path.split('.'):
        obj = getattr(obj, part)
    return obj


async def _await(x):
    return await x


def _call(lit, entry, extra):
    path, _, _, base = ENTRIES[entry]
    kwargs = copy.deepcopy(base)
    kwargs.update(extra)
    fn = _resolve(lit, path)
    result = fn(**kwargs)
    if inspect.isawaitable(result):
        asyncio.run(_await(result))


def _raw_params(exporter):
    found = []
    for span in exporter.get_finished_spans():
        attrs = span.attributes or {}
        for key in INV_KEYS:
            if key in attrs:
                found.append(attrs[key])
    assert found, 'no invocation parameters recorded'
    return found


def _last(exporter):
    raw = _raw_params(exporter)[-1]
    return raw, json.loads(raw)


def _assert_clean(raw, parsed):
    for name in CRED_NAMES:
        assert name not in parsed
    assert 'SECRET' not in raw
    assert '_secret_token_provider_fn' not in raw


def _received(lit, recorded_name):
    matches = [kw for (n, a, kw) in lit._test_calls if n == recorded_name]
    assert matches
    return matches[-1]


def test_s1_completion_all_credentials_exact(litellm_stub, exporter):
    extra = _creds()
    extra.update({'temperature': 0.5, 'max_tokens': 7})
    _call(litellm_stub, 'completion', extra)
    raw, parsed = _last(exporter)
    _assert_clean(raw, parsed)
    assert parsed == {'model': 'gpt-3.5-turbo', 'temperature': 0.5, 'max_tokens': 7}


@pytest.mark.parametrize('entry', list(ENTRIES))
def test_s1_every_entry_point_omits_credentials(litellm_stub, exporter, entry):
    extra = _creds()
    extra['temperature'] = 0.25
    _call(litellm_stub, entry, extra)
    for raw in _raw_params(exporter):
        parsed = json.loads(raw)
        _assert_clean(raw, parsed)
    raw, parsed = _last(exporter)
    assert parsed.get('temperature') == 0.25


def test_s1_repeated_calls_leave_no_state(litellm_stub, exporter):
    _call(litellm_stub, 'completion', _creds())
    _call(litellm_stub, 'completion', {'temperature': 0.1, 'api_base': 'https://example.invalid'})
    _call(litellm_stub, 'completion', _creds())
    raws = _raw_params(exporter)
    assert len(raws) == 3
    for raw in raws:
        _assert_clean(raw, json.loads(raw))
    assert json.loads(raws[1]) == {'model': 'gpt-3.5-turbo', 'temperature': 0.1, 'api_base': 'https://example.invalid'}
    assert json.loads(raws[0]) == {'model': 'gpt-3.5-turbo'}
    assert json.loads(raws[2]) == {'model': 'gpt-3.5-turbo'}


def test_s1_single_credential_each_alone(litellm_stub, exporter):
    creds = _creds()
    for name in CRED_NAMES:
        _call(litellm_stub, 'completion', {name: creds[name], 'top_p': 0.9})
    raws = _raw_params(exporter)
    assert len(raws) == len(CRED_NAMES)
    for raw in raws:
        parsed = json.loads(raw)
        _assert_clean(raw, parsed)
        assert parsed == {'model': 'gpt-3.5-turbo', 'top_p': 0.9}


def _valued(kind):
    out = {}
    for name in CRED_NAMES:
        if kind == 'string':
            out[name] = 'SECRET-' + name
        elif kind == 'mapping':
            out[name] = {'token': 'SECRET-' + name, 'nested': {'k': 'SECRET-n-' + name}}
        elif kind == 'callable':
            out[name] = _secret_token_provider_fn
        else:
            out[name] = None
    return out


@pytest.mark.parametrize('kind', ['string', 'mapping', 'callable', 'none'])
def test_s2_any_value_type_is_omitted(litellm_stub, exporter, kind):
    extra = _valued(kind)
    extra['max_tokens'] = 11
    _call(litellm_stub, 'completion', extra)
    raw, parsed = _last(exporter)
    _assert_clean(raw, parsed)
    assert parsed == {'model': 'gpt-3.5-turbo', 'max_tokens': 11}


@pytest.mark.parametrize('entry', ['aembedding', 'responses', 'anthropic_acreate'])
def test_s2_none_and_callable_values_other_entries(litellm_stub, exporter, entry):
    extra = {}
    for i, name in enumerate(CRED_NAMES):
        extra[name] = None if i % 2 == 0 else _secret_token_provider_fn
    extra['temperature'] = 0.3
    _call(litellm_stub, entry, extra)
    raw, parsed = _last(exporter)
    _assert_clean(raw, parsed)
    assert parsed.get('temperature') == 0.3


PROVIDER_SETTINGS = {
    'aws_region_name': 'us-west-2',
    'vertex_project': 'proj-x',
    'vertex_location': 'europe-west4',
    'api_base': 'https://example.invalid/v1',
    'api_version': '2024-01-01',
}


def test_s3_completion_keeps_provider_settings(litellm_stub, exporter):
    extra = _creds()
    extra.update(PROVIDER_SETTINGS)
    extra.update({'max_tokens': 5, 'stop': ['x'], 'metadata': {'team': 'a'}})
    _call(litellm_stub, 'completion', extra)
    raw, parsed = _last(exporter)
    _assert_clean(raw, parsed)
    expected = {'model': 'gpt-3.5-turbo', 'max_tokens': 5, 'stop': ['x'], 'metadata': {'team': 'a'}}
    expected.update(PROVIDER_SETTINGS)
    assert parsed == expected


@pytest.mark.parametrize('entry', ['embedding', 'aresponses', 'anthropic_create', 'completion_with_retries'])
def test_s3_other_entries_keep_provider_settings(litellm_stub, exporter, entry):
    extra = _creds()
    extra.update(PROVIDER_SETTINGS)
    extra['max_tokens'] = 33
    _call(litellm_stub, entry, extra)
    raw, parsed = _last(exporter)
    _assert_clean(raw, parsed)
    for key, value in PROVIDER_SETTINGS.items():
        assert parsed.get(key) == value
    assert parsed.get('max_tokens') == 33


@pytest.mark.parametrize('entry', ['completion', 'acompletion', 'embedding', 'aresponses', 'anthropic_create', 'anthropic_acreate'])
def test_s4_litellm_receives_credentials(litellm_stub, exporter, entry):
    creds = _creds()
    snapshot = {k: v for k, v in creds.items() if k != 'azure_ad_token_provider'}
    snapshot = copy.deepcopy(snapshot)
    _call(litellm_stub, entry, dict(creds))
    received = _received(litellm_stub, ENTRIES[entry][1])
    for name in CRED_NAMES:
        assert name in received
    assert received['azure_ad_token_provider'] is _secret_token_provider_fn
    for key, value in snapshot.items():
        assert received[key] == value
    for key, value in snapshot.items():
        assert creds[key] == value


def test_s4_none_and_mapping_credentials_passed_through(litellm_stub, exporter):
    hdrs = {'Authorization': 'Bearer SECRET-x'}
    _call(litellm_stub, 'completion', {'api_key': None, 'extra_headers': hdrs, 'headers': None})
    received = _received(litellm_stub, 'completion')
    assert 'api_key' in received and received['api_key'] is None
    assert 'headers' in received and received['headers'] is None
    assert received['extra_headers'] == {'Authorization': 'Bearer SECRET-x'}
    assert hdrs == {'Authorization': 'Bearer SECRET-x'}


def test_s5_completion_messages_and_proxy_request_left_out(litellm_stub, exporter):
    extra = _creds()
    extra['proxy_server_request'] = {'url': 'http://proxy.invalid', 'body': {}}
    extra['temperature'] = 0.2
    _call(litellm_stub, 'completion', extra)
    raw, parsed = _last(exporter)
    assert 'messages' not in parsed
    assert 'proxy_server_request' not in parsed
    assert parsed == {'model': 'gpt-3.5-turbo', 'temperature': 0.2}


def test_s5_embedding_input_left_out(litellm_stub, exporter):
    extra = _creds()
    extra['dimensions'] = 64
    _call(litellm_stub, 'embedding', extra)
    raw, parsed = _last(exporter)
    _assert_clean(raw, parsed)
    assert 'input' not in parsed
    assert parsed.get('dimensions') == 64


def test_s5_responses_input_model_tools_left_out(litellm_stub, exporter):
    extra = _creds()
    extra['tools'] = [{'type': 'function', 'name': 'f', 'parameters': {'type': 'object', 'properties': {}}}]
    extra['max_output_tokens'] = 9
    _call(litellm_stub, 'responses', extra)
    raw, parsed = _last(exporter)
    _assert_clean(raw, parsed)
    for key in ('input', 'model', 'tools'):
        assert key not in parsed
    assert parsed.get('max_output_tokens') == 9


def test_s5_anthropic_system_and_messages_left_out(litellm_stub, exporter):
    extra = _creds()
    extra['system'] = 'You are terse.'
    extra['temperature'] = 0.7
    _call(litellm_stub, 'anthropic_create', extra)
    raw, parsed = _last(exporter)
    _assert_clean(raw, parsed)
    assert 'system' not in parsed
    assert 'messages' not in parsed
    assert parsed.get('temperature') == 0.7
    assert parsed.get('max_tokens') == 16
