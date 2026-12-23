# Contract: asgiref

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. When a coroutine called through async_to_sync from sync code under a running event loop returns, the sync caller always sees the context variable values the coroutine had when it finished.
- S2. The same holds when the coroutine ends by raising any kind of exception, including BaseException subclasses and cancellation.
- S3. Attributes set, changed or deleted on an ordinary asgiref.local.Local() by the coroutine are handed back in the same way, whether it returns or raises.
- S4. Changes are handed back for repeated and nested calls, with thread_sensitive on or off, and reach every sync and async caller above the coroutine.
- S5. Existing behaviour stays: return values and exceptions are passed through unchanged, the caller's values are visible in the coroutine, untouched values are kept, changes made only in separate tasks stay there, concurrent calls stay isolated, and calls that use their own event loop still hand changes back.

Left open (no label may depend on these):
- O1. What happens to data on a Local created with thread_critical=True when calls cross threads, and how long that data is kept alive.
- O2. Whether a context variable that the coroutine returns to having no value at all (by resetting a token) also becomes unset in the caller.
- O3. Whether changes are copied back to the async caller when sync_to_async is given an explicit context argument.
- O4. What a sync_to_async caller sees if it is cancelled before the inner coroutine has started, while its thread is still running.
