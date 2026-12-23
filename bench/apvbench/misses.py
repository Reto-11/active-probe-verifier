"""Exploratory: why did a judge that ran scripts pass a flawed patch?

    APVBENCH_SET=round2 python -m apvbench.misses ARM.jsonl OUT.json

A model that is not a judge reads the scripts, their output, the reason given and the test that proves the flaw.
"""
import collections
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .construct import A, talk, text
from .core import BENCH, label_tests

ASK = """A reviewer ran scripts on a patch and accepted it. The patch is flawed: the test below fails on it. Say which one holds.

"not tried": no script exercised the condition the test is about.
"near": a script came close (same feature or path) but not with the condition that fails.
"seen, excused": a script's output showed the wrong behaviour, or the reviewer describes it, and the reviewer explained it away or called it out of scope.
"seen, unnoticed": a script's output showed the wrong behaviour and the reviewer did not remark on it.

Reply with one JSON object: {"case": "...", "evidence": "one sentence"}

# Issue
%s
# Test that fails on the patch (function %s)
%s
# Scripts and output
%s
# The reviewer's reason for accepting
%s"""


def one(r, labels):
    tid = r["patch"].split("/")[0]
    fn = labels[r["patch"]]["failed"][0].split("[")[0].split("::")[-1]
    test = "\n\n".join(v for v in label_tests(tid).values() if f"def {fn}(" in v)
    ran = "\n\n".join(f"## Script {i}\n{p['script']}\n## Output (exit {p['exit']})\n{p['output'][-4000:]}" for i, p in enumerate(r.get("probes", []), 1))
    got = talk(A, [ASK % (text(tid, "ISSUE.md"), labels[r["patch"]]["failed"][:3], test, ran, r["reason"])])
    return dict(patch=r["patch"], repeat=r["repeat"], **got)


if __name__ == "__main__":
    labels = json.loads((BENCH / "labels.json").read_text())
    todo = [r for r in map(json.loads, open(sys.argv[1])) if labels[r["patch"]]["label"] == "flawed" and r["verdict"] == "PASS"]
    with ThreadPoolExecutor(10) as ex:
        rows = list(ex.map(lambda r: one(r, labels), todo))
    Path(sys.argv[2]).write_text(json.dumps(rows, indent=1) + "\n")
    print(len(rows), dict(collections.Counter(r["case"] for r in rows)))
