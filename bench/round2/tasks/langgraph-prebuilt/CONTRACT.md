# Contract: langgraph-prebuilt

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. After override(state=X), the returned request has X as both request.state and request.runtime.state, and a tool run with it gets X through both InjectedState and ToolRuntime, with sync and async wrappers, for dict, list and BaseModel states, including an empty dict or list.
- S2. This also holds when state is overridden together with other attributes or in a chain of override calls; if state and runtime are passed together, state wins and the rest of the passed runtime is used as given.
- S3. Overriding state changes nothing else on the runtime: tool call id, config, context, store, stream writer, tools, execution info and server info stay the same.
- S4. override modifies no existing object: the original request, its runtime and a passed runtime keep their state, and other tool calls and other execute calls see only the state of their own request.
- S5. Overriding only the tool call leaves request.state and request.runtime.state as they were.
- S6. With runtime=None or a placeholder that is not a ToolRuntime, overriding state still works and the runtime is passed through untouched.

Left open (no label may depend on these):
- O1. Whether runtime.tool_call_id should follow a tool_call override that has a different id.
- O2. Whether request.state should follow when only runtime is overridden.
- O3. What assigning to request.state directly, without override, should do to runtime.state.
- O4. What override(state=None) should mean.
- O5. Which state type a tool gets when the node is reached through Send with bare tool calls.
