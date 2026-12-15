import json
import os
import tempfile

from shisai_replay import evidence as E

long1 = "tests/t.py::test_x[" + "a" * 13200 + "]"
long2 = long1[:-2] + "b]"
rows = [
    {"token": "T", "kind": "item", "nodeid": long1, "when": "call", "outcome": "passed"},
    {"token": "T", "kind": "item", "nodeid": long2, "when": "call", "outcome": "failed",
     "exc_type": "AssertionError"},
    {"token": "T", "kind": "item", "nodeid": "tests/t.py::ok", "when": "call", "outcome": "passed"},
    {"token": "T", "kind": "session", "exitstatus": 1},
]
text = "\n".join(json.dumps(r) for r in rows) + "\n"
ev = E.from_pytest_reports(text, exit_code=1, token="T")
print("source:", ev.source, "why:", ev.why)
print("passed:", ev.passed, "failed:", ev.failed_assert, "exact:", ev.exact)
for it in ev.items:
    print("item", len(it.nodeid), it.nodeid[:25], "...", it.nodeid[-30:], it.outcome)
print("distinct items:", len({it.nodeid for it in ev.items}))
