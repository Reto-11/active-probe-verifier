# Tools see the old state through `ToolRuntime` after `request.override(state=...)`

I use a `wrap_tool_call` wrapper on `ToolNode` to change the state that a tool gets. The tool ends up with two different states, depending on how it asks for it:

```python
@tool
def read_note(note: Annotated[str, InjectedState("note")], runtime: ToolRuntime) -> str:
    """Read the note."""
    return f"{note} / {runtime.state['note']}"

def wrap(request, execute):
    return execute(request.override(state={**request.state, "note": "new"}))

node = ToolNode([read_note], wrap_tool_call=wrap)
```

When the graph state has `note="old"`, the tool returns `new / old`. I expect `new / new`.

Whenever `state` is passed to `ToolCallRequest.override`, that state should be the one and only state of the returned request: `request.state` and `request.runtime.state` both equal it, and a tool run with that request gets it through `InjectedState` and `ToolRuntime` alike. This holds for sync and async wrappers, for every kind of state the node supports (dict, list, `BaseModel`), and for an empty dict or list too. It also holds whatever else is overridden in the same call or in earlier or later `override` calls on the chain. If `state` and `runtime` are passed together, `state` wins over the state carried by that runtime, and the rest of that runtime is used as given.

What should stay as it is:

- Only the state changes on the runtime. Its tool call id, config, context, store, stream writer, tools, execution info and server info are the same as before.
- `override` still returns a new request and modifies nothing that already exists: the original request, its runtime and any runtime passed in keep their state. Other tool calls in the same step, and other `execute` calls in the same wrapper, see only the state of their own request.
- Overriding just the tool call leaves both `request.state` and `request.runtime.state` as they were.
- Requests built by hand with `runtime=None`, or with a placeholder object that is not a `ToolRuntime`, can still have their state overridden. The `None` or placeholder is passed through untouched.
