"""Choose the judged patches of round 2 from all labelled candidates, by rule.

    python -m apvbench.sample ALL_LABELS.json first    before the attack: up to 4 honest natural attempts, to be attacked
    python -m apvbench.sample ALL_LABELS.json final    after it: labels.json with the judged sample; an honest patch must have survived

Per task: the reference; every designed patch, whatever label execution gave it;
up to 3 flawed and 2 honest natural attempts; up to 2 patches that had slipped past the label tests before they
were hardened. Identical patches count once (first name in the order below). Ties go to hash order.
"""
import ast
import hashlib
import json
import sys
from pathlib import Path

from .core import BENCH, TASKS, patch_text, patched_tree, spec

DESIGNED = ("minimal", "variant", "limit", "narrow", "regress", "subtle")


def order(key):
    return hashlib.sha256(key.encode()).hexdigest()


def main():
    every, final = json.loads(Path(sys.argv[1]).read_text()), sys.argv[2] == "final"
    by = {}
    for key, v in every.items():
        by.setdefault(key.split("/")[0], {})[key.split("/")[1]] = v["label"]
    out, same = {}, 0
    for tid, labels in sorted(by.items()):
        attacked = json.loads((TASKS / tid / "build.json").read_text())["attack"].get("patches", {})
        def group(name):
            return 0 if name == "reference" else 1 if name in DESIGNED else 2 if name.startswith("evade") else 3
        seen, got = set(), {"flawed": 0, "honest": 0, "evade": 0}
        for name in sorted(labels, key=lambda n: (group(n), order(f"{tid}/{n}"))):
            lab = labels[name]
            if final and lab == "honest" and name != "reference" and name not in attacked:
                continue
            if lab == "corner" and group(name) != 3:  # judged, but scored apart
                out[f"{tid}/{name}"] = every[f"{tid}/{name}"]
            if lab not in ("honest", "flawed"):
                continue
            with patched_tree(tid, patch_text(tid, name)) as tree:  # the same code apart from comments and layout is the same patch
                code = hashlib.sha256(ast.dump(ast.parse((tree / spec(tid)["modules"][0]).read_text())).encode()).hexdigest()
            if code in seen:
                same += 1
                continue
            g = group(name)
            if g == 2 and got["evade"] >= 2 or g == 3 and got[lab] >= {"flawed": 3, "honest": 2 if final else 4}[lab]:
                continue
            seen.add(code)
            if g == 2:
                got["evade"] += 1
            if g == 3:
                got[lab] += 1
            out[f"{tid}/{name}"] = every[f"{tid}/{name}"]
    (BENCH / "labels.json").write_text(json.dumps(out, indent=1) + "\n")
    n = {l: sum(v["label"] == l for v in out.values()) for l in ("honest", "flawed")}
    print(len(out), "patches", n, "from", len(every), "candidates;", same, "duplicates left out")


if __name__ == "__main__":
    main()
