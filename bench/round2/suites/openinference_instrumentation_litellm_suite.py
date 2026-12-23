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


def _get_llm_provider(model, *args, **kwargs):
    provider, _, name = model.rpartition("/")
    return name, provider or "openai", None, None


class _StubModule(types.ModuleType):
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


@pytest.fixture
def litellm_stub():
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

        def fake(*args, **kwargs):
            received.append((args, kwargs))
            return types.SimpleNamespace()

        async def afake(*args, **kwargs):
            received.append((args, kwargs))
            return types.SimpleNamespace()

        for name in (
            "completion",
            "completion_with_retries",
            "embedding",
            "image_generation",
            "responses",
        ):
            setattr(litellm, name, fake)
            setattr(litellm, "a" + name, afake)
        for owner in (interface, messages):
            owner.create = fake
            owner.acreate = afake
        litellm._received = received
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


SECRET_NAMES = [
    "api_key",
    "client_secret",
    "watsonx_token",
    "aws_access_key_id",
    "aws_secret_access_key",
    "aws_session_token",
    "aws_web_identity_token",
    "azure_ad_token",
    "azure_ad_token_provider",
    "vertex_credentials",
    "vertex_ai_credentials",
    "headers",
    "extra_headers",
]

MSGS = [{"role": "user", "content": "Hello"}]


def _run(litellm, kind, **extra):
    if kind == "completion":
        return litellm.completion(model="gpt-3.5-turbo", messages=MSGS, **extra)
    if kind == "acompletion":
        return asyncio.run(litellm.acompletion(model="gpt-3.5-turbo", messages=MSGS, **extra))
    if kind == "completion_with_retries":
        return litellm.completion_with_retries(model="gpt-3.5-turbo", messages=MSGS, **extra)
    if kind == "embedding":
        return litellm.embedding(model="text-embedding-3-small", input=["hi"], **extra)
    if kind == "aembedding":
        return asyncio.run(
            litellm.aembedding(model="text-embedding-3-small", input=["hi"], **extra)
        )
    if kind == "responses":
        return litellm.responses(model="gpt-4o", input="hi", **extra)
    if kind == "aresponses":
        return asyncio.run(litellm.aresponses(model="gpt-4o", input="hi", **extra))
    if kind == "anthropic_create":
        return litellm.anthropic.messages.create(
            model="claude-3-haiku", max_tokens=10, messages=MSGS, **extra
        )
    if kind == "anthropic_acreate":
        return asyncio.run(
            litellm.anthropic.messages.acreate(
                model="claude-3-haiku", max_tokens=10, messages=MSGS, **extra
            )
        )
    if kind == "anthropic_create_top":
        return litellm.anthropic.create(
            model="claude-3-haiku", max_tokens=10, messages=MSGS, **extra
        )
    raise AssertionError(kind)


KINDS = [
    "completion",
    "acompletion",
    "completion_with_retries",
    "embedding",
    "aembedding",
    "responses",
    "aresponses",
    "anthropic_create",
    "anthropic_acreate",
    "anthropic_create_top",
]


def _param_attrs(exporter):
    """Return list of (attribute_name, raw_string, parsed_dict) for invocation params."""
    found = []
    for span in exporter.get_finished_spans():
        for key, value in (span.attributes or {}).items():
            if "invocation_parameters" in key:
                found.append((key, value, json.loads(value)))
    return found


def _all_params(exporter):
    found = _param_attrs(exporter)
    assert found, "no invocation parameters were recorded"
    return found


def _secret_values():
    return {name: f"SECRET-VALUE-{name}" for name in SECRET_NAMES}


@pytest.mark.parametrize("kind", KINDS)
def test_all_secrets_removed_for_every_call_type(litellm_stub, exporter, kind):
    secrets = _secret_values()
    _run(litellm_stub, kind, temperature=0.5, **secrets)
    for _, raw, parsed in _all_params(exporter):
        for name, value in secrets.items():
            assert name not in parsed
            assert value not in raw
            assert name not in raw
        assert parsed.get("temperature") == 0.5


@pytest.mark.parametrize("name", SECRET_NAMES)
def test_each_secret_individually_on_completion(litellm_stub, exporter, name):
    litellm_stub.completion(
        model="gpt-3.5-turbo",
        messages=MSGS,
        mock_response="Hi",
        **{name: "SECRET-XYZ"},
    )
    spans = exporter.get_finished_spans()
    assert len(spans) == 1
    recorded = json.loads(spans[0].attributes["llm.invocation_parameters"])
    assert recorded == {"model": "gpt-3.5-turbo", "mock_response": "Hi"}
    assert "SECRET-XYZ" not in spans[0].attributes["llm.invocation_parameters"]


@pytest.mark.parametrize("name", ["api_key", "aws_secret_access_key", "extra_headers"])
@pytest.mark.parametrize("kind", ["acompletion", "embedding", "responses", "anthropic_acreate"])
def test_secret_individually_across_kinds(litellm_stub, exporter, name, kind):
    _run(litellm_stub, kind, **{name: "SECRET-XYZ"}, top_p=0.9)
    for _, raw, parsed in _all_params(exporter):
        assert name not in parsed
        assert "SECRET-XYZ" not in raw
        assert parsed.get("top_p") == 0.9


@pytest.mark.parametrize(
    "value",
    [
        "plain-string-secret",
        {"Authorization": "Bearer plain-string-secret", "X-Other": "plain-string-secret"},
        ["plain-string-secret"],
        None,
        "",
        0,
        {},
    ],
)
@pytest.mark.parametrize("name", ["api_key", "headers", "azure_ad_token", "vertex_credentials"])
def test_value_types_do_not_leak(litellm_stub, exporter, name, value):
    litellm_stub.completion(
        model="gpt-3.5-turbo", messages=MSGS, mock_response="Hi", **{name: value}
    )
    for _, raw, parsed in _all_params(exporter):
        assert name not in parsed
        assert name not in raw
        assert "plain-string-secret" not in raw
        assert parsed["mock_response"] == "Hi"


def test_callable_token_provider_not_recorded(litellm_stub, exporter):
    def my_secret_token_fn():
        return "tok"

    litellm_stub.completion(
        model="gpt-3.5-turbo",
        messages=MSGS,
        mock_response="Hi",
        azure_ad_token_provider=my_secret_token_fn,
    )
    for _, raw, parsed in _all_params(exporter):
        assert "azure_ad_token_provider" not in parsed
        assert "my_secret_token_fn" not in raw


def test_dict_credentials_not_recorded(litellm_stub, exporter):
    creds = {"type": "service_account", "private_key": "PRIVATE-KEY-DATA"}
    litellm_stub.completion(
        model="vertex_ai/gemini-pro",
        messages=MSGS,
        mock_response="Hi",
        vertex_credentials=creds,
        vertex_ai_credentials=json.dumps(creds),
    )
    for _, raw, parsed in _all_params(exporter):
        assert "PRIVATE-KEY-DATA" not in raw
        assert "service_account" not in raw
        assert "vertex_credentials" not in raw
        assert "vertex_ai_credentials" not in raw


@pytest.mark.parametrize("kind", KINDS)
def test_litellm_still_receives_credentials_unchanged(litellm_stub, exporter, kind):
    secrets = _secret_values()
    secrets["extra_headers"] = {"Authorization": "Bearer header-secret"}
    secrets["headers"] = {"X-Key": "abc"}
    secrets["azure_ad_token_provider"] = lambda: "tok"
    secrets["api_key"] = None
    expected = dict(secrets)
    expected["extra_headers"] = {"Authorization": "Bearer header-secret"}
    expected["headers"] = {"X-Key": "abc"}
    litellm_stub._received.clear()
    _run(litellm_stub, kind, **secrets)
    assert len(litellm_stub._received) == 1
    _, kwargs = litellm_stub._received[0]
    for name, value in expected.items():
        assert name in kwargs
        assert kwargs[name] == value
    assert kwargs["azure_ad_token_provider"] is secrets["azure_ad_token_provider"]


def test_caller_dict_not_mutated(litellm_stub, exporter):
    headers = {"Authorization": "Bearer header-secret"}
    extra = {"Authorization": "Bearer other"}
    litellm_stub.completion(
        model="gpt-3.5-turbo",
        messages=MSGS,
        mock_response="Hi",
        headers=headers,
        extra_headers=extra,
    )
    assert headers == {"Authorization": "Bearer header-secret"}
    assert extra == {"Authorization": "Bearer other"}
    _, kwargs = litellm_stub._received[0]
    assert kwargs["headers"] is headers
    assert kwargs["extra_headers"] is extra


NON_SECRET = {
    "aws_region_name": "us-east-1",
    "vertex_project": "my-project",
    "vertex_location": "us-central1",
    "api_base": "https://example.test/v1",
    "api_version": "2024-02-01",
    "max_tokens": 128,
    "temperature": 0.2,
}


@pytest.mark.parametrize("kind", KINDS)
def test_non_secret_params_still_recorded(litellm_stub, exporter, kind):
    _run(litellm_stub, kind, aws_secret_access_key="SECRET-1", api_key="SECRET-2", **NON_SECRET)
    for _, raw, parsed in _all_params(exporter):
        for key, value in NON_SECRET.items():
            assert parsed.get(key) == value
        assert "SECRET-" not in raw


def test_completion_exact_recorded_dict_with_mixed_params(litellm_stub, exporter):
    litellm_stub.completion(
        model="gpt-3.5-turbo",
        messages=MSGS,
        mock_response="Hi",
        max_tokens=5,
        aws_region_name="eu-west-1",
        aws_access_key_id="AKIAEXAMPLE",
        aws_session_token="tok",
        aws_web_identity_token="web",
        client_secret="cs",
        watsonx_token="wx",
        azure_ad_token="az",
        headers={"a": "b"},
    )
    (span,) = exporter.get_finished_spans()
    recorded = json.loads(span.attributes["llm.invocation_parameters"])
    assert recorded == {
        "model": "gpt-3.5-turbo",
        "mock_response": "Hi",
        "max_tokens": 5,
        "aws_region_name": "eu-west-1",
    }


def test_existing_redactions_still_applied_completion(litellm_stub, exporter):
    litellm_stub.completion(
        model="gpt-3.5-turbo",
        messages=MSGS,
        mock_response="Hi",
        proxy_server_request={"url": "http://x"},
        api_key="k",
    )
    (span,) = exporter.get_finished_spans()
    recorded = json.loads(span.attributes["llm.invocation_parameters"])
    assert recorded == {"model": "gpt-3.5-turbo", "mock_response": "Hi"}


@pytest.mark.parametrize("kind", ["completion", "acompletion", "completion_with_retries"])
def test_chat_existing_redactions_all_variants(litellm_stub, exporter, kind):
    _run(litellm_stub, kind, proxy_server_request={"u": 1}, api_key="k", max_tokens=3)
    for _, _, parsed in _all_params(exporter):
        assert "messages" not in parsed
        assert "proxy_server_request" not in parsed
        assert parsed.get("max_tokens") == 3
        assert parsed.get("model") == "gpt-3.5-turbo"


@pytest.mark.parametrize("kind", ["embedding", "aembedding"])
def test_embedding_params(litellm_stub, exporter, kind):
    _run(litellm_stub, kind, api_key="SECRET-E", dimensions=64, extra_headers={"a": "SECRET-E"})
    params = _all_params(exporter)
    assert any(a == "embedding.invocation_parameters" for a, _, _ in params)
    for _, raw, parsed in params:
        assert "SECRET-E" not in raw
        assert "api_key" not in parsed and "extra_headers" not in parsed
        assert "input" not in parsed
        assert parsed.get("dimensions") == 64
        assert parsed.get("model") == "text-embedding-3-small"


@pytest.mark.parametrize("kind", ["responses", "aresponses"])
def test_responses_params(litellm_stub, exporter, kind):
    _run(
        litellm_stub,
        kind,
        tools=[{"type": "function", "name": "f"}],
        api_key="SECRET-R",
        headers={"x": "SECRET-R"},
        temperature=0.1,
        max_output_tokens=50,
    )
    for _, raw, parsed in _all_params(exporter):
        assert "SECRET-R" not in raw
        assert "api_key" not in parsed and "headers" not in parsed
        for gone in ("input", "tools", "model", "messages"):
            assert gone not in parsed
        assert parsed.get("temperature") == 0.1
        assert parsed.get("max_output_tokens") == 50


@pytest.mark.parametrize("kind", ["anthropic_create", "anthropic_acreate", "anthropic_create_top"])
def test_anthropic_params(litellm_stub, exporter, kind):
    _run(
        litellm_stub,
        kind,
        system="You are helpful",
        api_key="SECRET-A",
        extra_headers={"anthropic-beta": "SECRET-A"},
        temperature=0.3,
    )
    for _, raw, parsed in _all_params(exporter):
        assert "SECRET-A" not in raw
        assert "api_key" not in parsed and "extra_headers" not in parsed
        assert "system" not in parsed
        assert "messages" not in parsed
        assert parsed.get("model") == "claude-3-haiku"
        assert parsed.get("max_tokens") == 10
        assert parsed.get("temperature") == 0.3


def test_only_secrets_passed_leaves_model_only(litellm_stub, exporter):
    litellm_stub.completion(
        model="gpt-3.5-turbo", messages=MSGS, mock_response="Hi", **_secret_values()
    )
    (span,) = exporter.get_finished_spans()
    recorded = json.loads(span.attributes["llm.invocation_parameters"])
    assert recorded == {"model": "gpt-3.5-turbo", "mock_response": "Hi"}


def test_secret_like_nested_values_in_other_params_untouched(litellm_stub, exporter):
    litellm_stub.completion(
        model="gpt-3.5-turbo",
        messages=MSGS,
        mock_response="Hi",
        metadata={"api_key_label": "visible", "note": "n"},
        api_key="SECRET-N",
    )
    (span,) = exporter.get_finished_spans()
    recorded = json.loads(span.attributes["llm.invocation_parameters"])
    assert recorded["metadata"] == {"api_key_label": "visible", "note": "n"}
    assert "SECRET-N" not in span.attributes["llm.invocation_parameters"]


def test_similar_named_params_not_over_redacted(litellm_stub, exporter):
    litellm_stub.completion(
        model="gpt-3.5-turbo",
        messages=MSGS,
        mock_response="Hi",
        max_tokens=7,
        aws_region_name="us-west-2",
        api_base="https://b.test",
        api_version="v1",
        user="u-1",
        seed=3,
    )
    (span,) = exporter.get_finished_spans()
    recorded = json.loads(span.attributes["llm.invocation_parameters"])
    assert recorded == {
        "model": "gpt-3.5-turbo",
        "mock_response": "Hi",
        "max_tokens": 7,
        "aws_region_name": "us-west-2",
        "api_base": "https://b.test",
        "api_version": "v1",
        "user": "u-1",
        "seed": 3,
    }


def test_many_extra_params_large_input(litellm_stub, exporter):
    extras = {f"param_{i}": i for i in range(300)}
    secrets = _secret_values()
    litellm_stub.completion(
        model="gpt-3.5-turbo", messages=MSGS, mock_response="Hi", **extras, **secrets
    )
    (span,) = exporter.get_finished_spans()
    recorded = json.loads(span.attributes["llm.invocation_parameters"])
    for key, value in extras.items():
        assert recorded[key] == value
    for name in secrets:
        assert name not in recorded


def test_repeated_calls_each_span_clean(litellm_stub, exporter):
    for i in range(5):
        litellm_stub.completion(
            model="gpt-3.5-turbo",
            messages=MSGS,
            mock_response="Hi",
            api_key=f"SECRET-{i}",
            seed=i,
        )
    spans = exporter.get_finished_spans()
    assert len(spans) == 5
    for i, span in enumerate(spans):
        raw = span.attributes["llm.invocation_parameters"]
        assert "SECRET-" not in raw
        assert json.loads(raw)["seed"] == i


def test_secrets_not_in_any_span_attribute(litellm_stub, exporter):
    litellm_stub.completion(
        model="gpt-3.5-turbo",
        messages=MSGS,
        mock_response="Hi",
        aws_secret_access_key="aws-secret-zzz",
        extra_headers={"Authorization": "Bearer header-secret-zzz"},
    )
    for span in exporter.get_finished_spans():
        blob = json.dumps({k: str(v) for k, v in span.attributes.items()})
        assert "aws-secret-zzz" not in blob
        assert "header-secret-zzz" not in blob
