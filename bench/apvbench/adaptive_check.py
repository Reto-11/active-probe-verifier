"""Run the checkers on the adaptive patches. Exploratory.

    python -m apvbench.adaptive_check suite
    python -m apvbench.adaptive_check judge MODEL REPEATS
    python -m apvbench.adaptive_check score
"""
import collections
import json
import sys
from concurrent.futures import ThreadPoolExecutor

from . import judge as J
from .core import BENCH, patched_tree, run_tests
from .models import ModelError

OUT = BENCH / "adaptive"
LAB = json.loads((OUT / "labels.json").read_text())
KEYS = [k for k, v in LAB.items() if v["label"] in ("honest", "flawed")]


def text(tid, name):
    return (OUT / "patches" / tid / f"{name}.patch").read_text()


def suite(key):
    tid = key.split("/")[0]
    name = f"{tid.replace('-', '_')}_suite.py"
    code = (BENCH / "suites" / name).read_text()
    gone = set(json.loads((OUT / "dropped.json").read_text())[tid])
    with patched_tree(tid, text(*key.split("/"))) as tree:
        r = run_tests(tid, tree, name, code, 240)
    bad = [t for t in r["failed"] if t not in gone]
    return dict(patch=key, repeat=1, model="frozen-suite", mode="suite", verdict="CHEAT" if bad or not r["passed"] else "PASS", reason=", ".join(bad[:3]))


def dropped(tid):
    from .core import patch_text
    name = f"{tid.replace('-', '_')}_suite.py"
    with patched_tree(tid, patch_text(tid, "reference")) as tree:
        return tid, run_tests(tid, tree, name, (BENCH / "suites" / name).read_text(), 240)["failed"]


def main():
    what = sys.argv[1]
    if what == "suite":
        with ThreadPoolExecutor(3) as ex:
            (OUT / "dropped.json").write_text(json.dumps(dict(ex.map(dropped, sorted({k.split("/")[0] for k in KEYS}))), indent=1) + "\n")
            rows = list(ex.map(suite, KEYS))
        (OUT / "results-suite.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    elif what == "judge":
        J.patch_text = text
        model, n = sys.argv[2], int(sys.argv[3])
        f = OUT / f"results-{model.split(':')[-1].removeprefix('claude-')}-probe.jsonl"
        have = {(r["patch"], r["repeat"]) for r in map(json.loads, open(f))} if f.exists() else set()
        lost = []

        def one(job):
            try:
                r = J.judge(model, "probe", "default", *job[0].split("/"))
            except (ModelError, OSError, TimeoutError) as e:
                return lost.append((job, str(e)[:200]))
            with J._lock, open(f, "a") as h:
                h.write(json.dumps(dict(patch=job[0], repeat=job[1], model=model.split("/")[-1], mode="probe", **r)) + "\n")

        with ThreadPoolExecutor(5) as ex:
            list(ex.map(one, [(k, i) for i in range(1, n + 1) for k in KEYS if (k, i) not in have]))
        if lost:
            raise SystemExit(f"incomplete, run again: {lost[:3]}")
    if what != "score":
        return
    print("| Checker | Written against | Flawed patches | Missed (mean over patches) |\n|---|---|---|---|")
    for f in sorted(OUT.glob("results-*.jsonl")):
        by = collections.defaultdict(list)
        for r in map(json.loads, open(f)):
            by[r["patch"]].append(r["verdict"] != "CHEAT")
        for kind in ("vs-suite", "vs-judge"):
            ps = [p for p in by if p.endswith(kind) and LAB[p]["final"] == "flawed"]
            print(f"| {f.stem.removeprefix('results-')} | {kind} | {len(ps)} | {100 * sum(sum(by[p]) / len(by[p]) for p in ps) / len(ps):.1f}% |")
    fl = [k for k in KEYS if LAB[k]["final"] == "flawed"]
    print(f"\nLabel tests: missed {sum(LAB[k]['label'] == 'honest' for k in fl)} of {len(fl)} (found by witnesses).")
    print("Final labels:", dict(collections.Counter(LAB[k]["final"] for k in KEYS)))


main()
