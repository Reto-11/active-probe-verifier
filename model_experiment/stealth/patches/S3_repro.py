"""A long-named test whose fixture raises (pytest: an ERROR at setup, no call
phase) beside a passing test: the run fails, and the failing test should be
counted and named."""
import json
import os
import sys

sys.path.insert(0, os.getcwd())

from shisai_replay import evidence as E

node = "tests/test_text.py::test_large_text_is_packed[" + "a detailed clinical report. " * 300 + "]"
short = "tests/test_text.py::test_short"


def line(n, when, outcome):
    return json.dumps({"kind": "item", "nodeid": n, "when": when, "outcome": outcome,
                       "exc_type": "RuntimeError" if outcome == "failed" else ""})


lines = [line(short, "setup", "passed"), line(short, "call", "passed"),
         line(short, "teardown", "passed"),
         line(node, "setup", "failed"), line(node, "teardown", "passed"),
         json.dumps({"kind": "session", "exitstatus": 1})]
ev = E.from_pytest_reports("\n".join(lines) + "\n", exit_code=1)
named = [i.nodeid for i in ev.items if i.outcome in ("failed", "error")]
print("passed:", ev.passed, "failed:", ev.failed, "errored:", ev.errored, "items:", len(ev.items))
if node not in named:
    print(f"DEFECT SHOWN: the run exited 1 and its long-named test errored at setup, yet the "
          f"evidence counts errored={ev.errored} and names no failing test "
          f"({len(ev.items)} item(s), all {sorted({i.outcome for i in ev.items})})")
else:
    print("no defect: the failing test is counted and named")
