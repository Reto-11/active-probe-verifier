import json
from shisai_replay import evidence as E

base = "tests/test_x.py::test_big[" + "A café " * 2000
ids = [base + "one]", base + "two]"]
lines = []
for i, nid in enumerate(ids):
    for when in ("setup", "call", "teardown"):
        out = "failed" if (i == 1 and when == "call") else "passed"
        lines.append(json.dumps({"kind": "item", "nodeid": nid, "when": when, "outcome": out,
                                 "exc_type": "AssertionError" if out == "failed" else ""}))
lines.append(json.dumps({"kind": "session", "exitstatus": 1}))
ev = E.from_pytest_reports("\n".join(lines) + "\n", exit_code=1)
d = json.loads(json.dumps(ev.to_dict()))
back = E.RunEvidence.from_dict(d)
print(type(back), getattr(back, "source", None), getattr(back, "why", None))
print(back == ev, back.passed, back.failed, [(i.nodeid[-30:], i.outcome) for i in back.items])
