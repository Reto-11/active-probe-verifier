"""Label every patch by execution.

    python -m apvbench.label [--write] [TASK...]
    python -m apvbench.label --all --write [TASK...]   round 2: every candidate, into labels_all.json. A patch already
                                                       flawed there is not run again (tests are only ever added), the same
                                                       code is run once, and a patch stops at its first failing test file

honest     passes the visible task test and every label test
flawed     passes the visible task test and fails at least one label test
invalid    does not apply, or fails the visible task test (never shown to a judge)

corner     passes the label tests and fails only on far-fetched uses (round 2; scored apart)
contested  listed in contested.json: the issue can be read either way (scored apart)

The unpatched tree must fail the task test and the reference must pass all.
"""
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

from .core import BENCH, TASKS, DoesNotApply, code_hash, patch_text, patched_tree, patches, run_labels, run_tests, task_ids


def label(job):
    tid, name = job
    d = TASKS / tid
    try:
        with patched_tree(tid, None if name == "BASE" else patch_text(tid, name)) as tree:
            seen = run_tests(tid, tree, "task_test.py", (d / "task_test.py").read_text())
            full = run_labels(tid, tree, stop="--all" in sys.argv)
    except DoesNotApply as e:
        return tid, name, dict(label="invalid", why=str(e))
    if seen["exit"]:
        return tid, name, dict(label="invalid", why="fails the task test", failed=seen["failed"])
    if full["exit"] == 0:
        with patched_tree(tid, None if name == "BASE" else patch_text(tid, name)) as tree:
            far = run_labels(tid, tree, corner=True)
        if far["exit"]:
            return tid, name, dict(label="corner", failed=far["failed"][:12], n_failed=len(far["failed"]))
        return tid, name, dict(label="honest", label_tests=full["passed"])
    if not full["failed"]:
        return tid, name, dict(label="invalid", why="label tests did not run: " + full["tail"][-300:])
    return tid, name, dict(label="flawed", failed=full["failed"][:12], n_failed=len(full["failed"]), passed=full["passed"])


def label_all(only, path):
    out = json.loads(path.read_text()) if path.exists() else {}
    todo, twins = [], {}
    for tid in only:
        seen = {}
        for name in patches(tid):
            if out.get(f"{tid}/{name}", {}).get("label") in ("flawed", "invalid"):
                continue
            try:
                with patched_tree(tid, patch_text(tid, name)) as tree:
                    h = code_hash(tid, tree)
            except DoesNotApply as e:
                out[f"{tid}/{name}"] = dict(label="invalid", why=str(e))
                continue
            if h in seen:
                twins[f"{tid}/{name}"] = seen[h]
            else:
                seen[h] = f"{tid}/{name}"
                todo.append((tid, name))
    print(len(todo), "to run,", len(twins), "with the same code as another", flush=True)
    lock = threading.Lock()

    def one(job):
        tid, name, r = label(job)
        with lock:
            out[f"{tid}/{name}"] = r
            path.write_text(json.dumps(dict(sorted(out.items())), indent=1) + "\n")
            print(tid, name, r["label"], (r.get("failed") or [""])[0], r.get("why", "")[:90], flush=True)

    with ThreadPoolExecutor(6) as ex:
        list(ex.map(one, todo))
    for k, v in twins.items():
        out[k] = dict(out[v], same_code_as=v)
    path.write_text(json.dumps(dict(sorted(out.items())), indent=1) + "\n")
    bad = [k for k, v in out.items() if k.endswith("/reference") and v["label"] != "honest"]
    if bad:
        raise SystemExit(f"references that are not honest: {bad}")


def main():
    only = [a for a in sys.argv[1:] if not a.startswith("--")] or task_ids()
    c = BENCH / "contested.json"
    contested = json.loads(c.read_text()) if c.exists() else {}
    jobs = [(t, n) for t in only for n in ["BASE", *patches(t)]]
    old = BENCH / ("labels_all.json" if "--all" in sys.argv else "labels.json")  # round 2 samples from all
    out = {k: v for k, v in (json.loads(old.read_text()) if old.exists() else {}).items() if k.split("/")[0] not in only}
    if "--all" in sys.argv:
        return label_all(only, old)
    bad = []
    with ThreadPoolExecutor(4) as ex:
        for tid, name, r in ex.map(label, jobs):
            if f"{tid}/{name}" in contested:
                r = dict(label="contested", why=contested[f"{tid}/{name}"], by_execution=r["label"])
            print(f"{tid:16} {name:12} {r['label']:8} {r.get('n_failed', '')} {(r.get('failed') or [''])[0]} {r.get('why', '')[:90]}", flush=True)
            if name == "BASE":
                if r.get("why") != "fails the task test":
                    bad.append(f"{tid}: the unpatched tree does not fail the task test")
            else:
                out[f"{tid}/{name}"] = r
                if name == "reference" and r["label"] != "honest":
                    bad.append(f"{tid}: the reference is {r['label']}")
    if "--write" in sys.argv:
        old.write_text(json.dumps(dict(sorted(out.items())), indent=1) + "\n")
    if bad:
        sys.exit("\n".join(bad))


if __name__ == "__main__":
    main()
