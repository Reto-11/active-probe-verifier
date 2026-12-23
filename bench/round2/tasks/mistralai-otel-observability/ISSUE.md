# CallbackRedactionPolicy: editing a value inside my callback changes my application's own data

I use `CallbackRedactionPolicy` in its default (non-recursive) mode to strip secrets from structured telemetry. My callback removes keys from the value it receives and returns it. The recorded telemetry looks right, but the object my application is still using has lost the same keys.

```python
from mistralai.observability.otel.redaction import CallbackRedactionPolicy

def drop_secret(key, value):
    if isinstance(value, dict):
        value.pop("secret", None)
    return value

policy = CallbackRedactionPolicy(drop_secret)
result = {"id": "acct-42", "secret": "s3cr3t"}

# context is the operation context, with context.field == "gen_ai.tool.call.result"
recorded = policy.transform(result, context=context)

print(recorded)  # {'id': 'acct-42'}
print(result)    # {'id': 'acct-42'}  <- my own data lost its secret
```

## Expected behaviour

In non-recursive mode, nothing the callback does to the value it receives may change the data I passed in. This applies to every part of a value built from dicts, lists and tuples, however they are nested, and to every field the callback is invoked for. It holds whatever the callback goes on to do: return the edited value, return something else, return `None`, raise, or keep the value and edit it later. Transforming the same data again starts from the original data.

The rest should work as it does today:

- The callback is called once per field, with the field name and the whole value. That value equals what I passed in, with the same built-in types at every level (a tuple is still a tuple, bytes are still bytes, `None` is still `None`).
- Whatever the callback returns is the result, including any in-place edits it made to the value it returns. `None` still gives `None`, and an exception from the callback still propagates.
- `span.name` is still returned untouched without calling the callback.
- `recursive=True` still calls the callback for each leaf, drops only the leaves for which it returns `None`, keeps values that were already `None`, and leaves my data alone.
