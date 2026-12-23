# Provider credentials end up in the invocation parameters recorded on spans

We trace LiteLLM calls with `LiteLLMInstrumentor` and found cloud credentials in our tracing backend. When a credential is passed as a keyword argument to a LiteLLM call, it is written in plain text to the span's recorded invocation parameters.

```python
litellm.completion(
    model="gpt-3.5-turbo",
    messages=[{"role": "user", "content": "Hello"}],
    mock_response="Hi",
    aws_secret_access_key="aws-secret",
    extra_headers={"Authorization": "Bearer header-secret"},
)
# llm.invocation_parameters on the span:
# {"model": "gpt-3.5-turbo", "mock_response": "Hi",
#  "aws_secret_access_key": "aws-secret",
#  "extra_headers": {"Authorization": "Bearer header-secret"}}
```

I expected only `model` and `mock_response` to be recorded there.

A keyword argument that carries credentials should never be recorded in the invocation parameters: neither its name nor its value should appear, whatever the value is (string, mapping, callable, `None`). The arguments in question are:

- `api_key`, `client_secret`, `watsonx_token`
- `aws_access_key_id`, `aws_secret_access_key`, `aws_session_token`, `aws_web_identity_token`
- `azure_ad_token`, `azure_ad_token_provider`
- `vertex_credentials`, `vertex_ai_credentials`
- `headers`, `extra_headers`

This should hold for every traced call that records invocation parameters, sync or async: chat completions (`completion`, `acompletion`, `completion_with_retries`), embeddings (`embedding.invocation_parameters`), the Responses API, and the Anthropic messages interface (`litellm.anthropic.messages.create` / `acreate`).

Only the recording should change. LiteLLM must still receive the credentials exactly as I passed them. All other parameters must still be recorded with their values, including non-secret provider settings such as `aws_region_name`, `vertex_project`, `vertex_location`, `api_base` and `api_version`, and token limits such as `max_tokens`. Whatever is already left out of the invocation parameters today (for example `messages`, `proxy_server_request`, embedding and Responses `input`, Responses `model` and `tools`, Anthropic `system`) should stay left out.
