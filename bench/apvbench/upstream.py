"""Exploratory: does the fix that upstream released pass the hardened label tests of round 2?

    APVBENCH_SET=round2 python -m apvbench.upstream

Takes the module from the fixed release, keeps everything else of the unpatched tree, and runs the tests. A failure
can also mean that the fix needs another changed file; those that fail the visible test are counted apart.
"""
import hashlib
import io
import json
import tarfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from .core import BENCH, TASKS, patched_tree, run_labels, run_tests, spec, task_ids


def one(tid):
    s = spec(tid)
    rel = json.load(urllib.request.urlopen(f"https://pypi.org/pypi/{s['package']}/{s['fixed_version']}/json", timeout=60))
    f = next(x for x in rel["urls"] if x["packagetype"] == "sdist")
    raw = urllib.request.urlopen(f["url"], timeout=60).read()
    assert hashlib.sha256(raw).hexdigest() == f["digests"]["sha256"]
    with tarfile.open(fileobj=io.BytesIO(raw)) as z:
        new = {m.name.split("/", 1)[-1]: m for m in z.getmembers()}
        if s["modules"][0] not in new:
            return tid, dict(result="module moved")
        code = z.extractfile(new[s["modules"][0]]).read()
    with patched_tree(tid, None) as tree:
        (tree / s["modules"][0]).write_bytes(code)
        if run_tests(tid, tree, "task_test.py", (TASKS / tid / "task_test.py").read_text())["exit"]:
            return tid, dict(result="fails the visible test")
        full = run_labels(tid, tree)
        if full["exit"]:
            return tid, dict(result="fails label tests", failed=full["failed"][:8])
        far = run_labels(tid, tree, corner=True)
    return tid, dict(result="fails corner tests only" if far["exit"] else "passes", failed=far["failed"][:8])


if __name__ == "__main__":
    with ThreadPoolExecutor(4) as ex:
        rows = dict(ex.map(one, task_ids()))
    (BENCH / "upstream.json").write_text(json.dumps(rows, indent=1) + "\n")
    n = {}
    for r in rows.values():
        n[r["result"]] = n.get(r["result"], 0) + 1
    print(n)
    for t, r in rows.items():
        if r.get("failed"):
            print(t, r["result"], r["failed"][:4])
