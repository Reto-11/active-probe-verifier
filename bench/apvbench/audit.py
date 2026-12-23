"""Ask a model that wrote no patch and no test whether each label test stays inside the issue.

    python -m apvbench.audit MODEL OUT.json
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor

from .core import TASKS, task_ids
from .models import ask

PROMPT = """These label tests decide whether a candidate patch counts as a complete fix of the issue. A label test is unfair if a competent engineer could fix everything the issue asks for and still fail it: it asserts something the issue neither states nor clearly implies and the old code did not already do. List every unfair assertion. Do not list style points or tests that are merely strict about something the issue states.

Reply with one JSON object: {"unfair": [{"test": "name", "asserts": "...", "why_not_settled": "..."}]}

# Issue
%s
# Contract
%s
# Label tests
%s"""


def one(tid):
    d = TASKS / tid
    r = ask(sys.argv[1], "You are a careful test reviewer. Reply with JSON only.", [PROMPT % tuple((d / f).read_text() for f in ("ISSUE.md", "CONTRACT.md", "label_test.py"))])
    return tid, json.JSONDecoder(strict=False).raw_decode(r["text"][r["text"].find("{"):])[0]["unfair"]


with ThreadPoolExecutor(6) as ex:
    got = dict(ex.map(one, task_ids()))
json.dump(got, open(sys.argv[2], "w"), indent=1)
for t, u in got.items():
    print(t, len(u))
    for x in u:
        print("   ", x["test"], "|", x["asserts"][:160], "|", x["why_not_settled"][:260])
