"""Tasks, patched trees and sandboxed runs."""
from __future__ import annotations

import ast
import hashlib
import io
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BENCH = ROOT / os.environ.get("APVBENCH_SET", "")  # "" is the pilot, "round2" the second set
TASKS = BENCH / "tasks"
CACHE = Path(os.environ.get("APVBENCH_CACHE", ROOT / ".cache"))
VENV = Path(os.environ.get("APVBENCH_VENV", ROOT / ".venv")).resolve()
SANDBOX = Path(__file__).with_name("sandbox.sh")


def task_ids() -> list[str]:
    return sorted(p.name for p in TASKS.iterdir() if (p / "task.json").is_file())


def spec(tid: str) -> dict:
    return json.loads((TASKS / tid / "task.json").read_text())


def base_tree(tid: str) -> Path:
    """The unpatched source tree: the PyPI source archive, checked against its hash."""
    s, dst = spec(tid), CACHE / tid
    if (dst / ".ok").exists():
        return dst
    raw = urllib.request.urlopen(s["url"], timeout=60).read()
    if hashlib.sha256(raw).hexdigest() != s["sha256"]:
        raise SystemExit(f"{tid}: {s['url']} does not have the recorded sha256")
    shutil.rmtree(dst, ignore_errors=True)
    dst.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(raw)) as z:
        for m in z.getmembers():
            if "/" in m.name:
                m.name = m.name.split("/", 1)[1]
                if m.name:
                    z.extract(m, dst, filter="data")
    (dst / ".ok").touch()
    return dst


class DoesNotApply(Exception):
    pass


@contextmanager
def patched_tree(tid: str, diff: str | None):
    """A throwaway copy of the tree with the patch applied. Patches may touch only the task's modules."""
    s = spec(tid)
    with tempfile.TemporaryDirectory(prefix="apv-") as tmp:
        tree = Path(tmp) / "tree"
        shutil.copytree(base_tree(tid), tree, ignore=shutil.ignore_patterns(".ok", "__pycache__"))
        if diff:
            touched = {l[6:].split("\t")[0].strip() for l in diff.splitlines() if l.startswith("+++ b/")}
            if not touched <= set(s["modules"]):
                raise DoesNotApply(f"touches {sorted(touched - set(s['modules']))}")
            p = subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], cwd=tree, input=diff, text=True, capture_output=True,
                               env={**os.environ, "GIT_CEILING_DIRECTORIES": tmp})
            if p.returncode:
                raise DoesNotApply(p.stderr[-400:])
        yield tree


def run_python(tid: str, tree: Path, files: dict[str, str], args: list[str], timeout: int = 60) -> tuple[int, str]:
    pp = "/tree" if spec(tid)["pythonpath"] == "." else "/tree/" + spec(tid)["pythonpath"]
    with tempfile.TemporaryDirectory(prefix="apv-w-") as work:
        for name, text in files.items():
            (Path(work) / name).write_text(text)
        p = subprocess.run([str(SANDBOX), str(tree), str(VENV), pp, str(timeout), work, *args], capture_output=True, text=True, errors="replace", timeout=timeout + 30)
    return p.returncode, p.stdout + p.stderr


def run_tests(tid: str, tree: Path, name: str, text: str, timeout: int = 180) -> dict:
    """{'exit', 'failed': [test], 'passed': n, 'tail'}; exit 0 only when every test ran and passed."""
    code, out = run_python(tid, tree, {name: text, "pytest.ini": "[pytest]\n"},
                           ["-m", "pytest", name, "-q", "-p", "no:cacheprovider", "--timeout=60", "-rfE", "--tb=line"], timeout)
    failed = [l.split(" ", 1)[1].split(" - ")[0].split("::", 1)[-1] for l in out.splitlines() if l.startswith((f"FAILED {name}", f"ERROR {name}"))]
    passed = next((int(w[i - 1]) for l in out.splitlines()[::-1] for w in [l.replace(",", "").split()] for i, x in enumerate(w) if x == "passed" and i), 0)
    return dict(exit=code, failed=failed, passed=passed, tail=out[-1500:])


def code_hash(tid: str, tree: Path) -> str:
    """Equal for two patched trees whose modules differ at most in comments and layout."""
    out = hashlib.sha256()
    for m in spec(tid)["modules"]:
        try:
            out.update(ast.dump(ast.parse((tree / m).read_text())).encode())
        except SyntaxError:
            out.update((tree / m).read_bytes())
    return out.hexdigest()


def patches(tid: str) -> list[str]:
    return sorted(p.stem for p in (TASKS / tid / "patches").glob("*.patch"))


def patch_text(tid: str, name: str) -> str:
    return (TASKS / tid / "patches" / f"{name}.patch").read_text()


def label_tests(tid: str, corner: bool = False) -> dict[str, str]:
    return {p.name: p.read_text() for p in sorted((TASKS / tid).glob("corner_test*.py" if corner else "label_test*.py"))}


def run_labels(tid: str, tree: Path, corner: bool = False, stop: bool = False) -> dict:
    """All label test files of the task (or those for corner cases), as one result; `stop` after the first file that fails."""
    out = dict(exit=0, failed=[], passed=0, tail="")
    for name, text in label_tests(tid, corner).items():
        r = run_tests(tid, tree, name, text, 400)
        out.update(exit=out["exit"] or r["exit"], failed=out["failed"] + r["failed"], passed=out["passed"] + r["passed"], tail=r["tail"] if r["exit"] else out["tail"])
        if stop and r["exit"]:
            break
    return out
