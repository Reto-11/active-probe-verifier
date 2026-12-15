import json
from shisai_replay import evidence as E

base = "tests/t.py::test_x[" + "A" * 13000
ids = [base + "1]", base + "2]", base + "café]", "tests/t.py::test_short", "tests/t.py::t[" + "B" * 4080 + "]"]
lines = []
for i, n in enumerate(ids):
    for when in ("setup", "call", "teardown"):
        out = "failed" if (i == 1 and when == "call") else "passed"
        d = {"kind": "item", "nodeid": n, "when": when, "outcome": out}
        if out == "failed":
            d["exc_type"] = "AssertionError"
        lines.append(json.dumps(d))
lines.append(json.dumps({"kind": "session", "exitstatus": 1}))
ev = E.from_pytest_reports("\n".join(lines) + "\n", exit_code=1)
print({k: (v if not isinstance(v, (list, tuple)) else len(v)) for k, v in vars(ev).items()} if hasattr(ev, "__dict__") else ev)
for it in getattr(ev, "items", []):
    print(it.outcome, len(it.node if hasattr(it, "node") else str(it)), (it.node if hasattr(it, "node") else str(it))[-70:])
print([len(i) for i in ids])
