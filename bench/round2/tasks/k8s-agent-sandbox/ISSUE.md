# Paths that start with `//` are not treated like paths that start with `/` on the sandboxd runtime

I use the synchronous client (`sandbox.files`) against a sandboxd sandbox. Some of our paths come from joining strings, so they sometimes start with two slashes. Those paths behave differently from the same path with one slash, and in one case this is dangerous:

```python
sandbox.files.delete("/", recursive=True)    # ValueError: names the sandbox root (good)
sandbox.files.delete("//", recursive=True)   # request is sent, and the sandbox root is cleared

sandbox.files.stat("/workspace/a.txt")       # GET v1/files/%2Fworkspace/a.txt?stat=true
sandbox.files.stat("//workspace/a.txt")      # GET v1/files/%2F/workspace/a.txt?stat=true
```

## Expected

On the sandboxd runtime, the number of slashes at the start of a path should not matter. A path with two or more leading slashes means the same as that path with one leading slash. This applies to the path that any `sandbox.files` operation works on (for `move` and `copy`, the source), with or without `allow_unsafe_paths` where that option exists:

- If the path comes down to the sandbox root, however it is spelled (`//`, `//.` and so on), it is handled as `/` is. `delete`, `mkdir`, `move`, `copy`, `read`, `read_to` and a default `write` raise `ValueError` and send no request. `stat`, `list`, `exists` and `extract` accept it and address the root.
- Otherwise the operation sends the same request as for the single-slash path. The path stays absolute and must not turn into a relative one.

## What should stay the same

- On sandboxd, relative paths stay relative and single-slash paths stay absolute. Repeated slashes and `.` segments inside a path are still dropped, characters such as spaces and `%` are still percent-encoded, and any path with a `..` segment is still refused with `ValueError`.
- The legacy python-runtime should not change at all. By default `write`, `read` and `read_to` remove the leading slashes and refuse a path that is only slashes. With `allow_unsafe_paths=True` the path is sent exactly as given, and `list` and `exists` also send it exactly as given. Operations that runtime does not support still raise `NotImplementedError`.
