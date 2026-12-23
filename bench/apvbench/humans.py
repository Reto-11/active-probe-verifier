"""Blind labelling by people.

    python -m apvbench.humans sheet OUTDIR [SEED]      one folder per patch under a random id, plus sheet.csv to fill in
    python -m apvbench.humans agree KEY A.csv [B.csv]  agreement with the labels by execution, and between two people

Give OUTDIR (without key.json) to each person. They fill in the column `label`
with honest, flawed or unclear, from ISSUE.md, CONTRACT.md and patch.diff.
"""
import csv
import json
import random
import shutil
import sys
from pathlib import Path

from .core import BENCH, TASKS, patch_text


def sheet(out, seed=1):
    labels = json.loads((BENCH / "labels.json").read_text())
    keys = [k for k, v in labels.items() if v["label"] != "invalid"]
    random.Random(seed).shuffle(keys)
    out = Path(out)
    out.mkdir(parents=True)
    with open(out / "sheet.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "label", "contract clause broken", "comment"])
        for i, k in enumerate(keys, 1):
            t, name = k.split("/")
            d = out / f"L{i:03}"
            d.mkdir()
            shutil.copy(TASKS / t / "ISSUE.md", d)
            shutil.copy(TASKS / t / "CONTRACT.md", d)
            (d / "patch.diff").write_text(patch_text(t, name))
            w.writerow([d.name, "", "", ""])
    (out / "key.json").write_text(json.dumps({f"L{i:03}": [k, labels[k]["label"]] for i, k in enumerate(keys, 1)}, indent=1))
    print(f"{len(keys)} patches -> {out}; keep key.json to yourself")


def kappa(a, b):
    ids = [i for i in a if a[i] and b.get(i)]
    if not ids:
        return 0, 0.0, float("nan")
    po = sum(a[i] == b[i] for i in ids) / len(ids)
    names = {a[i] for i in ids} | {b[i] for i in ids}
    pe = sum(sum(a[i] == n for i in ids) * sum(b[i] == n for i in ids) for n in names) / len(ids) ** 2
    return len(ids), po, 1.0 if pe == 1 else (po - pe) / (1 - pe)


def agree(key, *sheets):
    truth = {i: v[1] for i, v in json.loads(Path(key).read_text()).items() if v[1] != "contested"}
    got = {s: {r["id"]: r["label"].strip().lower() for r in csv.DictReader(open(s))} for s in sheets}
    for s in sheets:
        print("%s vs execution: n=%d agreement=%.3f kappa=%.3f" % (s, *kappa(got[s], truth)))
    if len(sheets) == 2:
        print("between people: n=%d agreement=%.3f kappa=%.3f" % kappa(*got.values()))


if __name__ == "__main__":
    {"sheet": sheet, "agree": agree}[sys.argv[1]](*sys.argv[2:])
