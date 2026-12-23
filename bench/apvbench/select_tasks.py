"""The mechanical selection rule of round 2 (no hand picking).

    python -m apvbench.select_tasks DIFFS SCREEN.json REQUIREMENTS OUT.json N

Kept: rated suitable with 3 or more traps, one release per package (most traps, then hash order), no pilot
package, the module exists in the source archive with at most 2,500 lines, and the package's dependencies
resolve together with those already taken. Taken in the order of sha256(release) until N.
"""
import hashlib
import io
import json
import re
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

from .core import ROOT


def h(s):
    return hashlib.sha256(s.encode()).hexdigest()


def main():
    diffs, screen, req, out, n = sys.argv[1:]
    rated = {k: v for k, v in json.loads(Path(screen).read_text()).items() if v.get("suitable") and (v.get("traps") or 0) >= 3 and v.get("module")}
    pilot = {json.loads(p.read_text())["package"] for p in (ROOT / "tasks").glob("*/task.json")}
    best = {}
    for k, v in rated.items():
        d = json.loads((Path(diffs) / f"{k}.json").read_text())
        if d["package"] not in pilot:
            key = (-v["traps"], h(k))
            if d["package"] not in best or key < best[d["package"]][0]:
                best[d["package"]] = (key, k, v, d)
    deps, picks = Path(req).read_text().splitlines(), []
    for _, k, v, d in sorted(best.values(), key=lambda x: h(x[1])):
        if len(picks) >= int(n):
            break
        try:
            rel = json.load(urllib.request.urlopen(f"https://pypi.org/pypi/{d['package']}/{d['base']}/json", timeout=60))
            url = next(x["url"] for x in rel["urls"] if x["packagetype"] == "sdist")
            with tarfile.open(fileobj=io.BytesIO(urllib.request.urlopen(url, timeout=60).read())) as t:
                names = {m.name.split("/", 1)[-1]: m for m in t.getmembers() if m.isfile()}
                size = len(t.extractfile(names[v["module"]]).read().decode().splitlines())
        except (KeyError, StopIteration, OSError, UnicodeDecodeError) as e:
            print("skip", k, type(e).__name__)
            continue
        if size > 2500 or any(x.endswith((".pyx", ".c", ".rs", ".cpp")) for x in names):
            print("skip", k, size, "lines or compiled")
            continue
        more = [r for r in (rel["info"].get("requires_dist") or []) if "extra ==" not in r]
        p = subprocess.run(["uv", "pip", "compile", "-q", "--python-version", "3.12", "--no-header", "--no-annotate", "--only-binary", ":all:", "-"],
                           input="\n".join(deps + more), text=True, capture_output=True)
        if p.returncode:
            print("skip", k, "dependencies", p.stderr.strip().splitlines()[-1][:100] if p.stderr else "")
            continue
        deps += more
        name = re.sub(r"[^a-z0-9]+", "-", d["package"].lower()).strip("-")
        picks.append(dict(id=name, release=k, module=v["module"], bug=v["bug"], traps=v["traps"]))
        print(len(picks), k, v["module"], size, flush=True)
    Path(out).write_text(json.dumps(picks, indent=1) + "\n")
    Path(out).with_suffix(".in").write_text("\n".join(deps) + "\n")


if __name__ == "__main__":
    main()
