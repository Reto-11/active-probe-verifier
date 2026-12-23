# HAR file is left broken when a `with harfile.open(...)` block raises

I record traffic with `harfile` during test runs. When something in the block raises after I have already recorded some entries, the resulting file is cut off and no JSON parser will load it, so I lose everything recorded up to that point.

```python
import harfile

with harfile.open("out.har") as har:
    har.add_entry(
        startedDateTime="2024-01-01T00:00:00+00:00",
        time=1,
        request=harfile.Request(method="GET", url="http://127.0.0.1/", httpVersion="HTTP/1.1"),
        response=harfile.Response(status=200, statusText="OK", httpVersion="HTTP/1.1"),
        timings=harfile.Timings(send=0, wait=0, receive=0),
    )
    raise RuntimeError("boom")
# json.load() on out.har now fails
```

Related: I can keep calling `add_entry` on a HAR file that is already closed. With an `io.StringIO` it reports nothing and appends text after the end of the document, which ruins it.

## Expected behaviour

If any exception, of whatever kind, leaves the block after at least one entry was added, the output should have the same content as if the block had ended normally at that point, with every entry added so far. If no entry had been added, the output should stay empty, as it does today. The exception still reaches the caller, and the HAR file counts as closed.

An entry only counts as added if its `add_entry` call returned. When the call raises because a value in the entry cannot be serialized to JSON (`bytes`, for example), the final output should be what it would have been had that call never been made, whether I catch the error and carry on or let it end the block.

Once a HAR file is closed, by whatever route, its output is final. `add_entry` should raise `ValueError` and write nothing, calling `close()` again should remain harmless, and an exception raised later in the block should not alter the output.

All of this should hold both for paths and for file objects I pass in. File objects I pass in should still be left open for me. Blocks that end normally and explicit `close()` calls should keep producing a complete document, including one with an empty `entries` list when nothing was added.
