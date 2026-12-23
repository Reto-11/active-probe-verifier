# Unusable `retry` values are sent to the client, and `bytearray` frames get mangled

I hit two cases where the bytes that reach the browser are not a usable event stream.

```python
from sse_starlette.event import ServerSentEvent, ensure_bytes

ServerSentEvent("foo", retry=True).encode()
# b'data: foo\r\nretry: True\r\n\r\n'
ServerSentEvent("foo", retry=-1).encode()
# b'data: foo\r\nretry: -1\r\n\r\n'

ensure_bytes(bytearray(b"data: token\n\n"), "\r\n")
# b"data: bytearray(b'data: token\\n\\n')\r\n\r\n"
```

**Retry.** A client ignores a `retry` field that is not made only of digits, so these mistakes go unnoticed. `retry` should be a non-negative integer number of milliseconds:

- A boolean is not an integer here and should be refused with `TypeError`, as values of other non-integer types (strings, floats) already are and should continue to be.
- A negative integer should be refused with `ValueError`.
- Zero and positive integers remain valid and are written exactly as today. `None` still means that there is no `retry` field.

This should hold however the value got onto the event: passed to `ServerSentEvent` or `JSONServerSentEvent`, given in a dict event, or assigned to the `retry` attribute of an existing event. In every case the error should be raised by the time the event is encoded, at the latest.

**Bytearray frames.** A `bytearray` handed over as a whole chunk, either to `ensure_bytes` or yielded from the content of an `EventSourceResponse`, is an already formatted frame, just like `bytes`. It should go out byte for byte, whatever it contains and whichever separator is configured. The result should be a real `bytes` object that does not change if I later clear or reuse my buffer.

Everything else that can be passed as a chunk (`bytes`, `memoryview`, strings, dicts, event objects, other values) should produce the same output as it does now, apart from the refused `retry` values above.
