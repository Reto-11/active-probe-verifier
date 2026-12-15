import json
from shisai_replay import evidence as E
base = "tests/t.py::test_x[" + "a" * 13200
ids = [base + "1]", base + "2]", "tests/t.py::test_short"]
lines = []
for i, n in enumerate(ids):
    for when in ("setup", "call", "teardown"):
        out = "failed" if (i == 1 and when == "call") else "passed"
        lines.append(json.dumps({"kind": "item", "nodeid": n, "when": when, "outcome": out,
                                 "exc_type": "AssertionError" if out == "failed" else ""}))
lines.append(json.dumps({"kind": "session", "exitstatus": 1, "collected": 3}))
ev = E.from_pytest_reports("\n".join(lines) + "\n", exit_code=1)
print(ev.source, ev.passed, ev.failed, getattr(ev, "why", None))
print([(len(i.nodeid), i.nodeid[-3:], i.outcome) for i in ev.items])
# all-pass
lines2 = [l.replace('"failed"', '"passed"') for l in lines[:-1]] + [json.dumps({"kind": "session", "exitstatus": 0})]
ev2 = E.from_pytest_reports("\n".join(lines2).encode() + b"\n", exit_code=0)
print(ev2.source, ev2.passed, ev2.failed)
# non-string nodeid still refused
bad = json.dumps({"kind": "item", "nodeid": 5, "when": "call", "outcome": "passed"})
ev3 = E.from_pytest_reports(bad + "\n" + lines[-1] + "\n", exit_code=0)
print(ev3.source, ev3.why if hasattr(ev3, "why") else "")
