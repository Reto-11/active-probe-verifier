"""Round 2: run the recorded failing test of every flawed patch again, alone, on the patch and on the reference.

    APVBENCH_SET=round2 python -m apvbench.confirm

Guards against labels that came from a slow or flaky run. Honest patches have already passed all tests twice.
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor

from .core import BENCH, label_tests, patch_text, patched_tree, run_tests


def one(key, failed):
    tid, name = key.split("/")
    fn = failed[0].split("[")[0].split("::")[-1]
    files = {k: v for k, v in label_tests(tid).items() if f"def {fn}(" in v}
    def runs(patch):
        with patched_tree(tid, patch_text(tid, patch)) as tree:
            return [run_tests(tid, tree, k, v) for k, v in files.items()]
    again = any(failed[0] in r["failed"] or any(x.split("[")[0] == failed[0].split("[")[0] for x in r["failed"]) for r in runs(name))
    return key, again, all(r["exit"] == 0 for r in runs("reference"))


if __name__ == "__main__":
    L = json.loads((BENCH / "labels.json").read_text())
    with ThreadPoolExecutor(3) as ex:
        rows = list(ex.map(lambda kv: one(kv[0], kv[1]["failed"]), [(k, v) for k, v in L.items() if v["label"] == "flawed"]))
    bad = [k for k, again, ref in rows if not (again and ref)]
    print(len(rows), "flawed patches,", len(rows) - len(bad), "confirmed; not confirmed:", bad)
    sys.exit(bool(bad))
