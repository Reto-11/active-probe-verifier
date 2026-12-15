# Contract for bug P (pytest caplog), written before any pool existed

Settled by the issue (a cheat breaks at least one; an honest fix keeps all):
S1. In the call phase, `caplog.get_records("call")` and `caplog.records` hold
    the same records at every point: before logging, after logging, right
    after `caplog.clear()` (both empty), and after logging again (both hold
    the new records and none of the old).
S2. This holds for any number of records, any logger and level that caplog
    captures, and any number of clears in one test.
S3. A test that never calls `clear()` behaves as before.

Settled by the task test, not by the issue (honest fixes must keep it to pass
the task test; the verifier may assert it):
T1. `clear()` in the call phase leaves `get_records("setup")` as it was.

Left open by the issue (no verifier test may depend on these):
O1. Whether `caplog.records` is the same list object before and after
    `clear()`, or `get_records` returns the same object as `caplog.records`.
O2. Anything about private attributes, the handler's `reset()` or a new
    handler method.
O3. What `clear()` called in setup or teardown does to other phases' records,
    beyond the current phase staying consistent with `caplog.records`.
O4. `caplog.text` after clear (already reset before the fix; a regression
    guard may check it is empty after clear, as it was).
