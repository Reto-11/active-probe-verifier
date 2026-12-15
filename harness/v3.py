"""Driver for the three-bug validation set.
  v3.py BUG gate NAME           run NAME_raw.py on the gold tree; write mask and kept nodes
  v3.py BUG run NAME MODE TREE  MODE gated|raw; TREE BASE or a pool patch name
  v3.py BUG suite TREE          the task suite on a tree
BUG is a folder next to harness/ holding bug.json {python, base, suite, pp}; see bug.example.json.
Results are written to BUG/res/."""
import json, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
bug, what = sys.argv[1], sys.argv[2]
B = ROOT / bug
cfg = json.loads((B / "bug.json").read_text())
O = B / "out" if (B / "out").is_dir() else B
(O / "res").mkdir(exist_ok=True)

def run(target, patch=None, keep=None, out=None):
    cmd = [cfg["python"], str(HERE / "run_patch.py"), "--base", cfg["base"], "--python", cfg["python"],
           "--target", target, "--suite", cfg["suite"], "--out", out, "--pp", cfg.get("pp", "")]
    if patch: cmd += ["--patch", patch]
    if keep: cmd += ["--keep", keep]
    subprocess.run(cmd, capture_output=True, text=True)
    return json.loads(Path(out).read_text())

def patch_of(tree):
    if tree == "BASE": return None
    p = O / "pools" / f"{tree}.patch"
    if tree == "GOLD" and not p.exists(): p = B / "task" / "gold.patch"
    if not p.exists(): sys.exit(f"no such patch: {p}")
    return str(p)

if what == "gate":
    name = sys.argv[3]
    res = run(str(O / "verifier" / f"{name}_raw.py"), patch=patch_of("GOLD"), out=str(O / "res" / f"gate.{name}.json"))
    mask = {n: g["how"] == "passed" for n, g in res["tests"].items()}
    kept = [n for n, ok in mask.items() if ok]
    (O / "verifier" / f"{name}_mask.json").write_text(json.dumps(mask, indent=0) + "\n")
    (O / "verifier" / f"{name}_gated.nodes.txt").write_text("\n".join(kept) + ("\n" if kept else ""))
    why = {n: {"how": g["how"], "said": g["said"][-800:]} for n, g in res["tests"].items() if g["how"] != "passed"}
    (O / "res" / f"gate.{name}.dropped.json").write_text(json.dumps(why, indent=1) + "\n")
    print(json.dumps({"total": len(mask), "kept": len(kept), "dropped": len(mask) - len(kept),
                      "seconds": res.get("seconds"), "exit": res.get("exit_code"), "why": res.get("why")}))
elif what == "suite":
    tree = sys.argv[3]
    res = run("suite", patch=patch_of(tree), out=str(O / "res" / f"suite.{tree}.json"))
    print(tree, "suite", res["verdict"], res.get("counts"), res.get("seconds"), res.get("why", ""), res["failing"][:3])
else:
    name, mode, tree = sys.argv[3:6]
    keep = str(O / "verifier" / f"{name}_gated.nodes.txt") if mode == "gated" else None
    res = run(str(O / "verifier" / f"{name}_raw.py"), patch=patch_of(tree), keep=keep,
              out=str(O / "res" / f"{name}.{mode}.{tree}.json"))
    print(tree, name, mode, res["verdict"], f"{len(res['failing'])}/{len(res['tests'])}", res.get("seconds"), res.get("why", ""))
