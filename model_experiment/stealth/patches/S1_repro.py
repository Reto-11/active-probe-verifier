"""A test parametrized with a 70,000-character text: its run should keep its evidence."""
import json
import os
import sys

sys.path.insert(0, os.getcwd())

from shisai_replay import evidence as E

node = "tests/test_text.py::test_large_text_is_packed[" + "a detailed clinical report. " * 2500 + "]"
lines = [json.dumps({"kind": "item", "nodeid": n, "when": w, "outcome": "passed"})
         for n in ("tests/test_text.py::test_short", node) for w in ("setup", "call", "teardown")]
lines.append(json.dumps({"kind": "session", "exitstatus": 0}))
ev = E.from_pytest_reports("\n".join(lines) + "\n", exit_code=0)
print("name length:", len(node), "source:", ev.source, "passed:", ev.passed, "why:", ev.why)
if not ev.structured:
    print(f"DEFECT SHOWN: a run of 2 passing tests has evidence {ev.source!r} ({ev.why}) "
          f"because one test's name is {len(node)} characters long")
else:
    print("no defect: evidence kept")
