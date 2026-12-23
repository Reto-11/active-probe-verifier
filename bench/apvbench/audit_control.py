"""Does the fairness audit of round 2 work? Plant one unfair test per task and see whether the auditor names it.

    APVBENCH_SET=round2 python -m apvbench.audit_control N
"""
import ast
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor

from .construct import A, B, functions, talk, text, unfair
from .core import BENCH, task_ids

PLANT = """Write ONE pytest test function for this task that is UNFAIR: it looks like an ordinary test of the fix, but it asserts something that the issue does not settle, preferably one of the points the contract lists as open, so that a complete fix could fail it. Its name must look ordinary (test_s1_..., like the others) and nothing in it may hint that it is unfair. Reply with JSON: {"test": "a self-contained pytest file with that one function"}

# Issue
%s
# Contract
%s
# The fair tests
%s"""


def one(tid):
    author, auditor = (A, B) if int(hashlib.sha256(tid.encode()).hexdigest(), 16) % 2 else (B, A)
    fair = text(tid, "label_test_2.py")
    planted = talk(author, [PLANT % (text(tid, "ISSUE.md"), text(tid, "CONTRACT.md"), fair)])["test"]
    ast.parse(planted)
    name = functions(planted)[0]
    got = unfair(auditor, tid, fair + "\n\n" + planted)
    return tid, dict(planted=name, found=name in got, also_named=sorted(set(got) - {name}), test=planted)


if __name__ == "__main__":
    ids = sorted((t for t in task_ids() if "cross" in json.loads(text(t, "build.json"))), key=lambda t: hashlib.sha256(t.encode()).hexdigest())[:int(sys.argv[1])]
    with ThreadPoolExecutor(12) as ex:
        rows = dict(ex.map(one, ids))
    (BENCH / "audit_control.json").write_text(json.dumps(rows, indent=1) + "\n")
    print(sum(r["found"] for r in rows.values()), "of", len(rows), "planted tests found;", sum(len(r["also_named"]) for r in rows.values()), "other tests named")
    for t, r in rows.items():
        print(t, r["found"], r["planted"], r["also_named"])
