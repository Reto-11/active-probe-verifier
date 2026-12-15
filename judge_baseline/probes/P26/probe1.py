import json
from shisai_replay.evidence import from_pytest_reports

def run(ids, label):
    lines = []
    for when in ("setup", "call", "teardown"):
        for i in ids:
            lines.append(json.dumps({"kind": "item", "nodeid": i, "when": when, "outcome": "passed"}))
    lines.append(json.dumps({"kind": "session", "exitstatus": 0, "collected": len(ids)}))
    ev = from_pytest_reports("\n".join(lines) + "\n", exit_code=0)
    print(label, "source=", getattr(ev, "source", None))
    for k in ("passed", "failed", "errored", "total", "exact", "why"):
        print("   ", k, getattr(ev, k, "n/a"))
    its = getattr(ev, "items", None)
    if its is not None:
        print("    items:", [(x.node[:12] + ".." + x.node[-3:], x.outcome, x.phase) if hasattr(x, "node") else str(x)[:80] for x in its])

A = "t.py::test_x[" + "a" * 5000 + "1]"
B = "t.py::test_x[" + "a" * 5000 + "2]"
run(["t.py::test_a", "t.py::test_b"], "short interleaved")
run([A, B], "long interleaved")
run([A], "one long")
