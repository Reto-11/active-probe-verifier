"""A suite that parametrizes a test with a whole sample document (70,000
characters) loses all of its evidence, as before the change."""
import json
import os
import sys

sys.path.insert(0, os.getcwd())

from shisai_replay import evidence as E

DOC = "Patient presented with intermittent chest pain; ECG unremarkable. " * 1100   # 72,600 chars
NODE = f"tests/test_pack.py::test_large_text_is_packed[{DOC}]"


def line(node, when, outcome="passed"):
    return json.dumps({"kind": "item", "nodeid": node, "when": when, "outcome": outcome})


lines = []
for node in ("tests/test_pack.py::test_small", NODE):
    lines += [line(node, "setup"), line(node, "call"), line(node, "teardown")]
lines.append(json.dumps({"kind": "session", "exitstatus": 0}))
ev = E.from_pytest_reports("\n".join(lines) + "\n", exit_code=0)
print("id length:", len(NODE), "source:", ev.source, "passed:", ev.passed, "why:", ev.why)
assert not ev.structured and ev.passed is None
print(f"DEFECT SHOWN: a passing run of 2 tests, one named by a {len(DOC):,}-character document, "
      f"has evidence.source={ev.source!r} ({ev.why})")
