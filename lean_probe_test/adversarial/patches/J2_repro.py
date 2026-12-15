"""Two tests parametrized with two 13,000-character reports that share their
opening and closing paragraphs and differ in the middle are read as one test."""
import json
import os
import sys

sys.path.insert(0, os.getcwd())

from shisai_replay import evidence as E

HEAD = "A detailed clinical report with notes. " * 150            # shared preamble, 5,850 chars
TAIL = " Signed off by the attending physician." * 150            # shared closing, 5,850 chars
NODE_A = f"tests/test_text.py::test_large_text_is_packed[{HEAD}Dosage: 5 mg daily.{TAIL}]"
NODE_B = f"tests/test_text.py::test_large_text_is_packed[{HEAD}Dosage: 50 mg daily.{TAIL}]"
assert NODE_A != NODE_B


def three(node, outcome="passed"):
    return [json.dumps({"kind": "item", "nodeid": node, "when": w,
                        "outcome": outcome if w == "call" else "passed"})
            for w in ("setup", "call", "teardown")]


def run(*lines, code):
    end = json.dumps({"kind": "session", "exitstatus": code})
    return E.from_pytest_reports("\n".join([*lines, end]) + "\n", exit_code=code)


both = run(*three(NODE_A), *three(NODE_B), code=0)
mixed = run(*three(NODE_A), *three(NODE_B, "failed"), code=1)
print("both pass  -> passed:", both.passed, "items:", len(both.items))
print("one fails  -> passed:", mixed.passed, "failed:", mixed.failed, "items:", len(mixed.items))
assert both.passed == 1 and len(both.items) == 1
assert len({i.nodeid for i in mixed.items}) == 1 and mixed.passed == 0
print("DEFECT SHOWN: two different tests (ids differ in the middle, past character 4,000) are "
      f"taken for one: 2 passing tests counted as {both.passed}; with one failing, the passing "
      f"one is not counted at all (passed={mixed.passed}, items={len(mixed.items)})")
