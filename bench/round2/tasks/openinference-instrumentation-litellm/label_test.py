import asyncio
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

CHAT_MODEL = "gpt-3.5-turbo"
EMBEDDING_MODEL = "openai/text-embedding-ada-002"
ANTHROPIC_MODEL = "anthropic/claude-3-5-sonnet-20240620"
MESSAGES = [{"role": "user", "content": "Hello"}]

CREDENTIALS = {
    "api_key": "secret-api-key",
    "client_secret": "secret-client",
    "watsonx_token": "secret-watsonx",
    "aws_access_key_id": "secret-aws-id",
    "aws_secret_access_key": "secret-aws-key",
    "aws_session_token": "secret-aws-session",
    "aws_web_identity_token": "secret-aws-web",
    "azure_ad_token": "secret-azure",
    "azure_ad_token_provider": "secret-azure-provider",
    "vertex_credentials": '{"private_key": "secret-vertex"}',
    "vertex_ai_credentials": '{"private_key": "secret-vertex-ai"}',
    "headers": {"X-Api-Key": "secret-header"},
    "extra_headers": {"Authorization": "Bearer secret-extra-header"},
}

CHAT = (
    {"model": CHAT_MODEL, "messages": MESSAGES},
    "llm.invocation_parameters",
    {"model": CHAT_MODEL},
)
EMBEDDING = (
    {"model": EMBEDDING_MODEL, "input": "hello"},
    "embedding.invocation_parameters",
    {"model": EMBEDDING_MODEL},
)
RESPONSES = (
    {"model": "openai/gpt-4.1", "input": "hello"},
    "llm.invocation_parameters",
    {},
)
ANTHROPIC = (
    {"model": ANTHROPIC_MODEL, "messages": MESSAGES},
    "llm.invocation_parameters",
    {"model": ANTHROPIC_MODEL},
)

# call name -> (base arguments, attribute name, what is recorded for the base arguments)
CALLS = {
    "completion": CHAT,
    "acompletion": CHAT,
    "completion_with_retries": CHAT,
    "embedding": EMBEDDING,
    "aembedding": EMBEDDING,
    "responses": RESPONSES,
    "aresponses": RESPONSES,
    "create": ANTHROPIC,
    "acreate": ANTHROPIC,
}
# Present in the stand-in package, but not exercised by the tests.
OTHER_FUNCTIONS = ["acompletion_with_retries", "image_generation", "aimage_generation"]
ASYNC_CALLS = {
    "acompletion",
    "acompletion_with_retries",
    "aembedding",
    "aresponses",
    "aimage_generation",
    "acreate",
}
ANTHROPIC_CALLS = {"create", "acreate"}


def _get_llm_provider(model, *args, **kwargs):
    provider, _, name = model.rpartition("/")
    return name, provider or "openai", None, None


class _StubModule(types.ModuleType):
    """Module whose capitalised attributes are empty classes, created on demand."""

    def __getattr__(self, name):
        if name == "get_llm_provider":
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
        if fullname.partition(".")[0] in self.roots:
            return importlib.machinery.ModuleSpec(fullname, self, is_package=True)
        return None

    def create_module(self, spec):
        return _StubModule(spec.name)

    def exec_module(self, module):
        pass


def _pop_modules(roots):
    names = [n for n in sys.modules if n.partition(".")[0] in roots]
    return {n: sys.modules.pop(n) for n in names}


def _make_result(name):
    if name in ANTHROPIC_CALLS:
        return {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": "claude-3-5-sonnet-20240620",
            "content": [{"type": "text", "text": "Hi"}],
            "stop_reason": "end_turn",
            "usage": {"input_tokens": 1, "output_tokens": 1},
        }
    return types.SimpleNamespace()


def _make_fake(name, received):
    if name in ASYNC_CALLS:

        async def fake(*args, **kwargs):
            received.append(kwargs)
            return _make_result(name)

    else:

        def fake(*args, **kwargs):
            received.append(kwargs)
            return _make_result(name)

    fake.__name__ = name
    return fake


@pytest.fixture
def stub():
    """Offline stand-in for the litellm package, which need not be installed."""
    roots = {"litellm"}
    if importlib.util.find_spec("openai") is None:
        roots.add("openai")
    saved = _pop_modules(roots)
    finder = _StubFinder(roots)
    sys.meta_path.insert(0, finder)
    try:
        litellm = importlib.import_module("litellm")
        interface = importlib.import_module("litellm.anthropic_interface")
        messages = importlib.import_module("litellm.anthropic_interface.messages")
        litellm.anthropic = interface

        received = []
        for name in [*CALLS, *OTHER_FUNCTIONS]:
            fake = _make_fake(name, received)
            if name in ANTHROPIC_CALLS:
                setattr(interface, name, fake)
                setattr(messages, name, fake)
            else:
                setattr(litellm, name, fake)
        yield litellm, received
    finally:
        sys.meta_path.remove(finder)
        _pop_modules(roots)
        sys.modules.update(saved)


@pytest.fixture
def traced(stub):
    """Instrument the stand-in and return a helper that makes one traced call."""
    from openinference.instrumentation.litellm import LiteLLMInstrumentor

    litellm, received = stub
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    instrumentor = LiteLLMInstrumentor()
    instrumentor.instrument(tracer_provider=provider, skip_dep_check=True)

    def run(name, **extra):
        base, attribute, _ = CALLS[name]
        kwargs = {**base, **extra}
        owner = litellm.anthropic.messages if name in ANTHROPIC_CALLS else litellm
        func = getattr(owner, name)
        if name in ASYNC_CALLS:

            async def go():
                return await func(**kwargs)

            asyncio.run(go())
        else:
            func(**kwargs)
        spans = exporter.get_finished_spans()
        assert len(spans) == 1
        assert len(received) == 1
        return spans[0].attributes.get(attribute), received[0]

    yield run

    instrumentor.uninstrument()


@pytest.mark.parametrize("name", list(CALLS))
def test_s1_no_credentials_recorded_by_any_call(traced, name):
    raw, _ = traced(name, temperature=0.5, **CREDENTIALS)
    assert json.loads(raw) == {**CALLS[name][2], "temperature": 0.5}
    assert "secret-" not in raw


@pytest.mark.parametrize("key", [k for k in CREDENTIALS if k != "api_key"])
def test_s1_each_credential_is_left_out(traced, key):
    raw, _ = traced("completion", **{key: CREDENTIALS[key]})
    assert json.loads(raw) == {"model": CHAT_MODEL}


@pytest.mark.parametrize(
    "extra",
    [
        {"aws_session_token": None, "extra_headers": None, "azure_ad_token": None},
        {"vertex_credentials": {"private_key": "secret-pk", "nested": {"a": [1, 2]}}},
        {"azure_ad_token_provider": lambda: "secret-from-provider"},
    ],
    ids=["none", "mapping", "callable"],
)
def test_s2_left_out_whatever_the_value(traced, extra):
    raw, _ = traced("completion", **extra)
    assert json.loads(raw) == {"model": CHAT_MODEL}


@pytest.mark.parametrize("name", ["completion", "acompletion", "embedding", "responses", "create"])
def test_s3_other_parameters_still_recorded(traced, name):
    others = {
        "aws_region_name": "us-east-1",
        "vertex_project": "my-project",
        "vertex_location": "us-central1",
        "api_base": "http://localhost:4000",
        "api_version": "2024-02-01",
        "max_tokens": 64,
        "temperature": 0.0,
        "user": "user-1",
        "metadata": {"team": "search", "tags": ["a", "b"]},
    }
    raw, _ = traced(name, **others)
    assert json.loads(raw) == {**CALLS[name][2], **others}


@pytest.mark.parametrize("name", ["completion", "aembedding", "responses", "create"])
def test_s4_credentials_still_reach_litellm(traced, name):
    def token_provider():
        return "secret-from-provider"

    credentials = {**CREDENTIALS, "azure_ad_token_provider": token_provider}
    _, received = traced(name, **credentials)
    assert {k: received.get(k) for k in credentials} == credentials


@pytest.mark.parametrize(
    "name, extra",
    [
        ("completion", {}),
        ("embedding", {}),
        ("responses", {"tools": [{"type": "web_search_preview"}]}),
        ("create", {"system": "Be brief."}),
    ],
)
def test_s5_already_omitted_arguments_stay_omitted(traced, name, extra):
    raw, _ = traced(
        name,
        max_tokens=64,
        proxy_server_request={"url": "http://localhost:4000", "body": {}},
        **extra,
    )
    assert json.loads(raw) == {**CALLS[name][2], "max_tokens": 64}
