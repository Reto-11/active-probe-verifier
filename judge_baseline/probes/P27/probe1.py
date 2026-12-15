import json
from shisai_replay.evidence import from_pytest_reports

base = "tests/test_x.py::test_t[" + "a" * 5000
def run(ids, outcomes):
    lines = []
    for i, o in zip(ids, outcomes):
        for when in ("setup", "call", "teardown"):
            lines.append(json.dumps({"kind": "item", "nodeid": i, "when": when,
                                     "outcome": o if when == "call" else "passed"}))
    lines.append(json.dumps({"kind": "session", "exitstatus": 1 if "failed" in outcomes else 0}))
    ev = from_pytest_reports("\n".join(lines) + "\n", exit_code=1 if "failed" in outcomes else 0)
    print("source:", getattr(ev, "source", None), "exact:", getattr(ev, "exact", None))
    for a in ("passed", "failed", "errored", "skipped", "why"):
        print(" ", a, getattr(ev, a, None))
    its = getattr(ev, "items", None) or ()
    print("  n items", len(its), [(len(x.nodeid) if hasattr(x, "nodeid") else str(x)[:60], getattr(x, "outcome", None)) for x in its])

print("--- ascii-distinct long ids")
run([base + "x]", base + "y]"], ["passed", "failed"])
print("--- non-ascii-distinct long ids (e-acute vs e-grave)")
run([base + "café]", base + "cafè]"], ["passed", "failed"])
print("--- non-ascii-distinct, both pass")
run([base + "é]", base + "è]"], ["passed", "passed"])
print("--- short non-ascii-distinct control")
run(["t.py::t[é]", "t.py::t[è]"], ["passed", "failed"])
