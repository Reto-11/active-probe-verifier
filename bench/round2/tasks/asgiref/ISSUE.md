# Context changes made by a coroutine are sometimes lost after `async_to_sync` returns

We have an async application that calls sync code with `sync_to_async`, and that sync code calls back into async code with `async_to_sync`. The inner coroutine sets a `contextvars.ContextVar`, which the sync code reads afterwards. Usually this works, but now and then, mostly on a busy machine, the sync code still sees the old value, as if the coroutine had never set it.

```python
import asyncio
import contextvars
from asgiref.sync import async_to_sync, sync_to_async

user = contextvars.ContextVar("user", default="anonymous")

async def login():
    user.set("alice")

def view():
    async_to_sync(login)()
    return user.get()   # normally "alice", occasionally "anonymous"

async def main():
    print(await sync_to_async(view)())

asyncio.run(main())
```

## Expected behaviour

Whenever a call made through `async_to_sync` ends, the calling sync code must see the context values as the coroutine left them at the moment it finished. This must hold on every call, not just most of the time, and however the coroutine finishes: a call that ends in an exception of any kind, cancellation included, hands its changes back just as a call that returns does.

The same goes for attributes set, changed or deleted on an ordinary `asgiref.local.Local()`. It also holds for repeated and nested calls, with `thread_sensitive` either on or off, so that a change made at the innermost level reaches each sync and async caller above it.

Everything else should stay as it is. Return values and exceptions reach the caller unchanged, the coroutine still sees the values its caller had set, and values it does not touch are left alone. Changes made only inside a separate task that the coroutine starts stay in that task, and concurrent calls do not see each other's values. Calls that run the coroutine in an event loop of their own already hand changes back, and must continue to do so.
