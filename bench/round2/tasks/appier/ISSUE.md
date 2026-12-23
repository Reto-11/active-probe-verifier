# HTTPError.read_json() raises instead of returning None when the error body is unusable

When a request fails I catch `appier.HTTPError` and call `read_json()` to see whether the server sent a structured error. If the body is plain HTML I get `None`, which is what I rely on. With some servers, though, `read_json()` itself blows up inside my error handler and hides the original HTTP problem:

```python
import io
import appier

body = io.BytesIO(b"<html><body>caf\xe9</body></html>")
error = appier.HTTPError(body, code=404, extended=False)
error.read_json()  # UnicodeDecodeError, expected None
```

The same kind of thing happens when the connection breaks while the error body is being fetched: the connection's exception comes out of `read_json()`.

## Expected behaviour

`read_json()` returns the parsed JSON value if the body can be obtained and is valid JSON, and returns `None` in every other case. No ordinary exception (any `Exception`), of whatever type, should come out of it, whether the problem is in getting the body, in its encoding or in its contents. That includes an `HTTPError` that has no underlying response at all (`HTTPError(None, ...)`). It holds for the response the error was created with, for one passed as `read_json(error=...)`, and for errors created with `extended` on or off.

A bytes body is always taken as strict UTF-8. If it is not valid UTF-8 the answer is `None`, even if the rest looks like JSON: no replacing or dropping of characters, and no guessing of another encoding such as Latin-1 or UTF-16.

## What should stay as it is

- Valid JSON of any type (objects, lists, strings, numbers, `false`, empty containers) is returned as parsed, for bytes bodies and for bodies that are already text. Empty or non-JSON bodies give `None`.
- `read()` is not meant to become lenient. It returns the body exactly as received, and if fetching the body fails it raises the original exception, also after `read_json()` has returned `None`.
- A body that was fetched successfully is fetched only once, however many times `read()` and `read_json()` are called, even if it was not usable as JSON. A failed fetch is not remembered: the next call tries again and can succeed.
- `KeyboardInterrupt` and `SystemExit` raised while fetching the body still propagate from `read_json()`.
