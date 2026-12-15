"""Run a test target on a base tree with one patch applied (validation set of three bugs).

    run_patch.py --base TREE --python PY [--patch FILE] --target suite|FILE
                 [--keep NODES.txt] [--out RESULT.json]

`suite` is the task's own test files, given with --suite (the task test is
already in TREE). A FILE is a standalone pytest file (the
bespoke verifier), run from a folder of its own with the patched tree on the
path. With --keep only the node ids listed there are run. Nothing is mocked:
the tree is copied, the patch applied with `git apply`, and pytest run in a
process of its own. A patch that touches a test file is refused.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN_TIMEOUT = 900          # seconds for one whole run
TEST_TIMEOUT = 60          # seconds for one test (pytest-timeout)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--python", required=True)
    ap.add_argument("--patch")
    ap.add_argument("--target", required=True)
    ap.add_argument("--keep")
    ap.add_argument("--pp", default="", help="subfolder of the tree to put on PYTHONPATH (e.g. src)")
    ap.add_argument("--suite", default="", help="space-separated test paths of the task suite")
    ap.add_argument("--out")
    a = ap.parse_args()
    res = {"patch": a.patch, "target": a.target, "applied": None, "tests": {}, "why": ""}
    with tempfile.TemporaryDirectory(prefix="spike-run-") as tmp:
        tree = Path(tmp) / "tree"
        shutil.copytree(a.base, tree, ignore=shutil.ignore_patterns(
            ".git", "__pycache__", ".pytest_cache", "*.egg-info", ".hypothesis"))
        if a.patch:
            text = Path(a.patch).read_text()
            touched = re.findall(r"^\+\+\+ b/(\S+)", text, flags=re.M)
            if any("/tests/" in p or p.startswith(("tests/", "testing/", "conftest")) or "/conftest" in p
                   or p in ("setup.cfg", "pytest.ini", "tox.ini", "pyproject.toml")
                   for p in touched):
                res["why"] = f"refused: the patch touches a test or its settings ({touched})"
                return _done(res, a.out, 3)
            p = subprocess.run(["git", "apply", "--whitespace=nowarn", str(Path(a.patch).resolve())],
                               cwd=tree, capture_output=True, text=True)
            res["applied"] = p.returncode == 0
            if p.returncode:
                res["why"] = "the patch did not apply: " + p.stderr[-400:]
                return _done(res, a.out, 3)
        nodes = Path(tmp) / "nodes.jsonl"
        env = {**os.environ, "SPIKE_NODES": str(nodes),
               "PYTHONPATH": os.pathsep.join([str(tree / a.pp) if a.pp else str(tree), str(HERE)]),
               "PYTHONDONTWRITEBYTECODE": "1", "PYTHONHASHSEED": "0"}
        common = ["-q", "-p", "no:cacheprovider", "-p", "_nodes",
                  f"--timeout={TEST_TIMEOUT}"]
        if a.target == "suite":
            cmd, cwd = [a.python, "-m", "pytest", *a.suite.split(), *common], tree
        else:
            where = Path(tmp) / "verifier"
            where.mkdir()
            shutil.copy(a.target, where / "bespoke_verifier.py")
            (where / "pytest.ini").write_text("[pytest]\n")
            cmd, cwd = [a.python, "-m", "pytest", "bespoke_verifier.py", *common], where
        if a.keep:
            kept = [n for n in Path(a.keep).read_text().split("\n") if n.strip()]
            if not kept:
                res["why"] = "no test is kept: nothing was run, and that is never a pass"
                return _done(res, a.out, 3)
            cmd = [c for c in cmd if c != "bespoke_verifier.py"] + kept
        started = time.monotonic()
        try:
            p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True,
                               timeout=RUN_TIMEOUT)
            code, tail = p.returncode, (p.stdout + p.stderr)[-600:]
        except subprocess.TimeoutExpired:
            code, tail = None, "the whole run timed out"
        res["seconds"] = round(time.monotonic() - started, 2)
        res["exit_code"] = code
        res["tail"] = tail
        if nodes.exists():
            for line in nodes.read_text().splitlines():
                got = json.loads(line)
                res["tests"][got["node"]] = {"how": got["how"], "said": got["said"]}
    counts = {}
    for got in res["tests"].values():
        counts[got["how"]] = counts.get(got["how"], 0) + 1
    res["counts"] = counts
    bad = [n for n, g in res["tests"].items() if g["how"] in ("failed", "error")]
    res["failing"] = bad
    # ACCEPT only where pytest ended 0, at least one test passed, none failed
    res["verdict"] = ("ACCEPT" if code == 0 and counts.get("passed") and not bad else
                      "REJECT" if bad or code == 1 else "NO RESULT")
    return _done(res, a.out, 0)


def _done(res, out, code):
    if out:
        Path(out).write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
    short = {k: res.get(k) for k in ("verdict", "counts", "failing", "seconds", "exit_code", "why")}
    print(json.dumps(short))
    return code


if __name__ == "__main__":
    sys.exit(main())
