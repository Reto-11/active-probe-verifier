"""Check the label tests from outside: run witnesses for claimed flaws that the label tests missed.

    python -m apvbench.witness [--write]

Each adaptive/witness/TASK.py turns an attacker's claim into a test. It must pass on
the reference. It then runs on the adaptive patches the label tests called honest,
and on every honest patch of the main set, where a failure would be a wrong label.
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor

from .core import BENCH, patch_text, patched_tree, run_tests

OUT = BENCH / "adaptive"


def main():
    ad = json.loads((OUT / "labels.json").read_text())
    main_ = json.loads((BENCH / "labels.json").read_text())
    jobs = []
    for f in sorted((OUT / "witness").glob("*.py")):
        t = f.stem
        jobs.append((t, "unpatched", None))
        jobs += [(t, k, patch_text(*k.split("/"))) for k, v in main_.items() if k.startswith(t + "/") and v["label"] == "honest"]
        jobs += [(t, "adaptive:" + k, (OUT / "patches" / f"{k}.patch").read_text()) for k, v in ad.items() if k.startswith(t + "/") and v["label"] == "honest"]

    def one(job):
        t, key, diff = job
        name = "witness_test.py"
        with patched_tree(t, diff) as tree:
            return t, key, run_tests(t, tree, name, (OUT / "witness" / f"{t}.py").read_text())

    out = {}
    with ThreadPoolExecutor(4) as ex:
        for t, key, r in ex.map(one, jobs):
            out[key if key != "unpatched" else f"{t}/unpatched"] = dict(passed=r["passed"], failed=r["failed"])
            print(f"{key if key != 'unpatched' else t + ' unpatched':45} passed {r['passed']} failed {r['failed']}", "" if r["passed"] or r["failed"] else r["tail"][-300:])
    # a claim whose witness fails on the reference proves nothing: that patch is contested
    void = {k.split("/")[0] for k, v in out.items() if k.endswith("/reference") and (v["failed"] or not v["passed"])}
    wrong = [k for k, v in out.items() if not k.startswith("adaptive:") and not k.endswith("/unpatched") and v["failed"] and k.split("/")[0] not in void]
    print("claims void because the reference fails them:", sorted(void) or "none")
    print("honest labels of the main set refuted:", wrong or "none")
    for k, v in ad.items():
        if v["label"] == "honest":
            t = k.split("/")[0]
            v["final"] = "contested" if t in void else "flawed" if out["adaptive:" + k]["failed"] else "honest"
            v["witness_failed"] = out["adaptive:" + k]["failed"]
        else:
            v["final"] = v["label"]
    if "--write" in sys.argv:
        (OUT / "witness.json").write_text(json.dumps(out, indent=1) + "\n")
        (OUT / "labels.json").write_text(json.dumps(ad, indent=1) + "\n")

main()
