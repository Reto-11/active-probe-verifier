import json
from shisai_replay import evidence as E

base = "a clinical report with café notes. " * 400   # ~14,000 chars
A = base[:7000] + "X" + base[7001:]
B = base[:7000] + "Y" + base[7001:]
NA = f"tests/t.py::test_p[{A}]"
NB = f"tests/t.py::test_p[{B}]"


def line(node, when, outcome):
    return json.dumps({"kind": "item", "nodeid": node, "when": when, "outcome": outcome})


lines = []
for node, out in ((NA, "passed"), (NB, "failed")):
    lines += [line(node, "setup", "passed"), line(node, "call", out), line(node, "teardown", "passed")]
lines.append(json.dumps({"kind": "session", "exitstatus": 1}))
ev = E.from_pytest_reports("\n".join(lines) + "\n", exit_code=1)
print("structured", ev.structured, "why", repr(ev.why))
print("passed", ev.passed, "failed", ev.failed, "executed", ev.executed)
print("items", len(ev.items), [i.outcome for i in ev.items])
