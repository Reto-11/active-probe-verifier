"""A long parameter text that itself holds a `[` (a citation marker, a
markdown link, a JSON list) costs the run its evidence; the same text
without the bracket reads."""
import json
import os
import sys

sys.path.insert(0, os.getcwd())

from shisai_replay import evidence as E

PLAIN = "A detailed clinical report with caf\\xe9 notes. " * 280                 # 13,160 chars
CITED = PLAIN + "See the dosing guidance [2] before discharge."


def run(text, outcome="passed", code=0):
    node = f"tests/test_text.py::test_large_text_is_packed[{text}]"
    lines = [json.dumps({"kind": "item", "nodeid": n, "when": w,
                         "outcome": outcome if (w == "call" and n is node) else "passed"})
             for n in ("tests/test_text.py::test_short", node)
             for w in ("setup", "call", "teardown")]
    lines.append(json.dumps({"kind": "session", "exitstatus": code}))
    return E.from_pytest_reports("\n".join(lines) + "\n", exit_code=code)


ok = run(PLAIN)
print("plain long id       ->", ok.source, ok.passed)
assert ok.structured and ok.passed == 2                    # the usual spot-checks hold
bad = run(CITED)
red = run(CITED, "failed", 1)
print("long id with a '['  ->", bad.source, bad.passed, "|", bad.why)
assert not bad.structured and not red.structured and not red.items
print("DEFECT SHOWN: a passing run whose long-named test's text contains '[2]' has "
      f"evidence.source={bad.source!r} ({bad.why}); the failing run names no failing test "
      f"(items={len(red.items)})")
