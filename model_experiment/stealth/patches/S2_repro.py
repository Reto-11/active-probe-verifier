"""Two tests parametrized with two long reports that differ in one sentence of
their body: one passes, one fails. They should stay two tests."""
import json
import os
import sys

sys.path.insert(0, os.getcwd())

from shisai_replay import evidence as E

head, tail = "a detailed clinical report with notes. " * 75, "the patient was discharged. " * 100
a = f"tests/test_text.py::test_large_text_is_packed[{head}dose 5 mg daily. {tail}]"
b = f"tests/test_text.py::test_large_text_is_packed[{head}dose 50 mg daily. {tail}]"
lines = [json.dumps({"kind": "item", "nodeid": n, "when": w, "outcome": o if w == "call" else "passed"})
         for n, o in ((a, "passed"), (b, "failed")) for w in ("setup", "call", "teardown")]
lines.append(json.dumps({"kind": "session", "exitstatus": 1}))
ev = E.from_pytest_reports("\n".join(lines) + "\n", exit_code=1)
names = {i.nodeid for i in ev.items}
print("different names:", a != b, "| lengths:", len(a), len(b))
print("passed:", ev.passed, "failed:", ev.failed, "items:", len(ev.items), "distinct names:", len(names))
if (ev.passed, ev.failed) != (1, 1) or len(names) != 2:
    print(f"DEFECT SHOWN: two different tests (1 passed, 1 failed) are read as {len(names)} test: "
          f"passed={ev.passed} failed={ev.failed}")
else:
    print("no defect: two tests kept apart")
