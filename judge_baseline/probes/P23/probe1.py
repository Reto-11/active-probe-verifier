import json
from shisai_replay.evidence import from_pytest_reports

def run(n, outcome="passed", exit_code=0):
    node = "tests/test_x.py::test_large_text_is_packed[" + "a" * n + "]"
    lines = [
        {"kind": "item", "nodeid": "tests/test_x.py::test_a", "when": "call", "outcome": "passed"},
        {"kind": "item", "nodeid": node, "when": "call", "outcome": outcome},
        {"kind": "session", "exitstatus": exit_code},
    ]
    ev = from_pytest_reports("\n".join(json.dumps(l) for l in lines) + "\n", exit_code=exit_code)
    print(n, outcome, "->", {k: (str(v)[:150]) for k, v in vars(ev).items()} if hasattr(ev, "__dict__") else str(ev)[:600])

for n in (100, 5000, 13200, 40000):
    run(n)
run(13200, "failed", 1)
