import json
from shisai_replay import evidence as E

LONG = "x" * 5000
lines = [
    {"kind": "item", "nodeid": "t.py::ok", "when": "call", "outcome": "passed"},
    {"kind": "item", "nodeid": "t.py::long[" + LONG + "]", "when": "call", "outcome": "failed"},
    {"kind": "session", "exitstatus": 1},
]
text = "\n".join(json.dumps(l) for l in lines) + "\n"
ev = E.from_pytest_reports(text, exit_code=1)
print("structured", ev.structured, "why", repr(ev.why))
print("passed", ev.passed, "failed", ev.failed, "executed", ev.executed)
for i in ev.items:
    print("item", i.outcome, len(i.nodeid), i.nodeid[:40], "...", i.nodeid[-60:])

# control: a long name with a bad 'when' must still be refused, loudly
bad = [{"kind": "item", "nodeid": "t.py::long[" + LONG + "]", "when": "bogus", "outcome": "passed"},
       {"kind": "session", "exitstatus": 0}]
ev2 = E.from_pytest_reports("\n".join(json.dumps(l) for l in bad) + "\n", exit_code=0)
print("control structured", ev2.structured, "why", repr(ev2.why))
