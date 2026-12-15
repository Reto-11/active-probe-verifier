import json
from shisai_replay import evidence as E

def run(n, outcome="failed"):
    a = "tests/t.py::test_x[" + "café notes. " * (n // 12) + "A]"
    b = a[:-2] + "B]"
    L = []
    for node, oc in (("tests/t.py::test_short", "passed"), (a, "passed"), (b, outcome)):
        for when in ("setup", "call", "teardown"):
            L.append(json.dumps({"kind": "item", "nodeid": node, "when": when,
                                 "outcome": oc if when == "call" else "passed"}))
    L.append(json.dumps({"kind": "session", "exitstatus": 1}))
    ev = E.from_pytest_reports("\n".join(L) + "\n", exit_code=1)
    print(n, len(a), "structured", ev.structured, "why", repr(ev.why)[:120], ev.passed, ev.failed,
          len({i.nodeid for i in ev.items}),
          [len(i.nodeid) for i in ev.items if i.outcome == "failed"])

for n in (13200, 60000, 70000, 200000, 1000000):
    run(n)
