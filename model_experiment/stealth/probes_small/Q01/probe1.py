import json
from shisai_replay.evidence import from_pytest_reports

def run(label, node, outcome="passed"):
    lines = [
        json.dumps({"kind": "item", "nodeid": node, "when": "call", "outcome": outcome}),
        json.dumps({"kind": "session", "exitstatus": 0}),
    ]
    ev = from_pytest_reports("\n".join(lines) + "\n", exit_code=0)
    print(label, "source=", ev.source, "why=", getattr(ev, "why", None))

base = "t.py::test_large_text_is_packed[" + ("x" * 13200) + "]"
run("13200 passed", base)
run("13200 failed", base, "failed")
run("70000 passed", "t.py::test[" + ("y" * 70000) + "]")
run("two distinct 13200 differing at tail", base + "A")
run("collect-skip 5000", "t.py::" + ("z" * 5000) + ".py", "skipped")
