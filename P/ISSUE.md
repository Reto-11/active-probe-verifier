# Conflict between caplog.get_records and caplog.clear

(pytest-dev/pytest issue 9877. Summary of the opening post.)

**Problem.** Calling `caplog.clear()` breaks the link between
`caplog.get_records(when)` and `caplog.records`. During phase setup, both
point to the same underlying list, but `caplog.clear()` replaces
`caplog.records` with a new list instead of clearing it or updating the stored
reference. As a result, once `caplog.clear()` runs, `caplog.get_records("call")`
becomes frozen: it retains stale pre-clear log records and never receives new
records logged afterward.

**Expected behavior.** Before a log call, after logging a message, immediately
after `caplog.clear()`, and after logging new messages post-clear,
`caplog.get_records("call")` must stay consistent with `caplog.records` (empty
right after clear, and reflecting new records logged afterward).
