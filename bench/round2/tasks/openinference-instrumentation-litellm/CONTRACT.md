# Contract: openinference-instrumentation-litellm

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. None of the thirteen listed credential arguments appears, by name or value, in the recorded invocation parameters of any traced call that records them: completion, acompletion, completion_with_retries, embedding, aembedding, responses, aresponses, and Anthropic messages create and acreate.
- S2. A listed credential argument is left out whatever its value is: string, mapping, callable or None.
- S3. All other parameters are still recorded with their values, including non-secret provider settings (aws_region_name, vertex_project, vertex_location, api_base, api_version) and token limits.
- S4. LiteLLM still receives the credential arguments exactly as the caller passed them.
- S5. Arguments already left out of the invocation parameters (messages, proxy_server_request, embedding and Responses input, Responses model and tools, Anthropic system) stay left out.

Left open (no label may depend on these):
- O1. Whether credentials nested inside other recorded parameters, such as metadata or extra_body, should be scrubbed.
- O2. Whether credential-like arguments that are not in the list, or differently cased spellings of listed names, should be left out.
- O3. Whether secrets that appear in other span data, such as message content or exception text, should be masked.
- O4. Whether an omitted credential should leave some other trace on the span, such as a count or a flag elsewhere.
- O5. Whether LiteLLM functions that produce no span today, such as acompletion_with_retries, should be traced.
