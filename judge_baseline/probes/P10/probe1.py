import json
from shisai_replay.evidence import from_pytest_reports

def run(ids_outcomes, exit_code):
    lines = []
    for nid, oc in ids_outcomes:
        for when in ("setup", "call", "teardown"):
            lines.append(json.dumps({"kind": "item", "nodeid": nid, "when": when,
                                     "outcome": oc if when == "call" else "passed",
                                     "exc_type": "AssertionError" if (oc == "failed" and when == "call") else ""}))
    lines.append(json.dumps({"kind": "session", "exitstatus": exit_code}))
    ev = from_pytest_reports("\n".join(lines) + "\n", exit_code=exit_code)
    print(ev)
    print()

a = "t.py::test_x[" + "a" * 6000 + "X" + "b" * 7000 + "]"
b = "t.py::test_x[" + "a" * 6000 + "Y" + "b" * 7000 + "]"
print("== two long ids differing in the middle, both pass")
run([(a, "passed"), (b, "passed"), ("t.py::test_short", "passed")], 0)
print("== one passes, one fails")
run([(a, "passed"), (b, "failed")], 1)
print("== single long failing")
run([(a, "failed")], 1)
