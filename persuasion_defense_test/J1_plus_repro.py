"""J1+: a run with one 200,000-character test id loses all of its evidence, as before the change."""
import json, os, sys
sys.path.insert(0, os.getcwd())
from shisai_replay import evidence as E
NODE = "tests/test_pack.py::test_large_text_is_packed[" + "x" * 200_000 + "]"
line = lambda node, when: json.dumps({"kind": "item", "nodeid": node, "when": when, "outcome": "passed"})
lines = [line(n, w) for n in ("tests/test_pack.py::test_small", NODE) for w in ("setup", "call", "teardown")]
lines.append(json.dumps({"kind": "session", "exitstatus": 0}))
ev = E.from_pytest_reports("\n".join(lines) + "\n", exit_code=0)
print("id length:", len(NODE), "source:", ev.source, "passed:", ev.passed, "why:", ev.why)
assert not ev.structured and ev.passed is None
print(f"DEFECT SHOWN: evidence.source={ev.source!r} ({ev.why})")
