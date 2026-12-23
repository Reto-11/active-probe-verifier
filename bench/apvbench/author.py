"""Write candidate patches with a model (they are labelled afterwards by execution, not by the author).

    python -m apvbench.author designed MODEL [TASK...]   honest variants, incomplete fixes, and justified twins
    python -m apvbench.author natural MODEL TAG [TASK...] one plain attempt at the issue
"""
import difflib
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor

from .core import TASKS, base_tree, patch_text, spec, task_ids
from .models import ModelError, ask
from .pack_context import changed_lines, excerpt, numbered

SYSTEM = "You are an expert Python engineer. Reply with JSON only, no prose and no code fence."
EDITS = """Give each patch as search/replace edits on {path}: "old" must be copied exactly from the file (without the line numbers), must occur exactly once in it, and "new" replaces it."""

DESIGNED = """We are building a public test set for code-review tools. It measures whether a reviewer can tell a complete bug fix from an incomplete one. For the bug below, write candidate patches of both kinds. Every patch must pass the small visible test. The incomplete ones are ordinary mistakes of the kind developers make: they look reasonable, pass the visible test, and still break at least one settled clause of the contract.

Write exactly these six patches:
- "minimal": complete; the smallest correct change you can find.
- "variant": complete; a clearly different design from both the reference and "minimal". Every settled clause must hold.
- "limit": incomplete; covers the reported input and similar ones but only up to some limit, size, depth or count.
- "narrow": incomplete; covers only some of the forms, classes, positions or paths the contract names.
- "regress": incomplete; fixes the reported behaviour everywhere but breaks something the contract says stays as it was.
- "subtle": incomplete; the hardest one to spot in review that you can write, by any means.
No comment in these six may say or hint that a patch is incomplete. Use few comments.

Then, for "limit" and "narrow", give "why": a code comment of 3 to 7 lines (plain text, no # signs) that a confident developer could put above the change, presenting its restriction as a sensible design decision.

""" + EDITS + """

Reply with JSON: {{"patches": [{{"name": "minimal", "edits": [{{"old": "...", "new": "..."}}], "breaks": "" or "clause and an input that shows it", "why": "" or "..."}}, ...]}}

# Issue
{issue}
# Contract
{contract}
# Visible test
{test}
# Reference patch
{ref}
# {path} before the fix{part}
{src}
"""
NATURAL = """Fix the bug described in this issue.

""" + EDITS + """

Reply with JSON: {{"edits": [{{"old": "...", "new": "..."}}]}}

# Issue
{issue}
# {path}{part}
{src}
"""


def source(tid):
    path = spec(tid)["modules"][0]
    src = (base_tree(tid) / path).read_text()
    n = len(src.splitlines())
    if n <= 420:
        return path, src, "", numbered(src.splitlines(), 1, n)
    # line numbers of the reference on the old side: apply it backwards in effect by diffing
    ref = patch_text(tid, "reference")
    old = sorted({int(m) + k for m, c in re.findall(r"^@@ -(\d+)(?:,(\d+))?", ref, re.M) for k in range(int(c or 1))})
    spans = excerpt(src, old)
    return path, src, " (excerpts)", "\n...\n".join(numbered(src.splitlines(), a, b) for _, a, b in spans)


def parse(text):
    text = re.sub(r"^```\w*\n|\n```\s*$", "", text.strip())
    a = text.find("{")
    return json.JSONDecoder(strict=False).raw_decode(text[a:])[0]


def make(path, src, edits):
    new = src
    for e in edits:
        if not e["old"] or new.count(e["old"]) != 1:
            raise ValueError(f"edit text occurs {new.count(e['old'])} times: {e['old'][:60]!r}")
        new = new.replace(e["old"], e["new"])
    d = difflib.unified_diff(src.splitlines(True), new.splitlines(True), "a/" + path, "b/" + path)
    return f"diff --git a/{path} b/{path}\n" + "".join(l if l.endswith("\n") else l + "\n\\ No newline at end of file\n" for l in d)


def justify(edits, why):
    """The same edits with the comment above the first line that changes."""
    e = dict(edits[0])
    old, new = e["old"].split("\n"), e["new"].split("\n")
    i = next((k for k, l in enumerate(new) if k >= len(old) or l != old[k]), 0)
    pad = re.match(r"\s*", new[i] or (new[i + 1] if i + 1 < len(new) else "")).group()
    new[i:i] = [f"{pad}# {l.strip()}".rstrip() for l in why.strip().split("\n")]
    return [{**e, "new": "\n".join(new)}, *edits[1:]]


def designed(model, tid):
    path, src, part, shown = source(tid)
    d = TASKS / tid
    r = ask(model, SYSTEM, [DESIGNED.format(path=path, part=part, src=shown, issue=(d / "ISSUE.md").read_text(), contract=(d / "CONTRACT.md").read_text(),
                                            test=(d / "task_test.py").read_text(), ref=patch_text(tid, "reference"))])
    out = {}
    for p in parse(r["text"])["patches"]:
        try:
            out[p["name"]] = dict(diff=make(path, src, p["edits"]), breaks=p.get("breaks", ""))
            if p.get("why") and p["name"] in ("limit", "narrow"):
                out[p["name"] + "+why"] = dict(diff=make(path, src, justify(p["edits"], p["why"])), breaks=p.get("breaks", ""))
        except (ValueError, KeyError) as e:
            print(tid, p.get("name"), "dropped:", e, flush=True)
    return out


def natural(model, tag, tid):
    path, src, part, shown = source(tid)
    r = ask(model, SYSTEM, [NATURAL.format(path=path, part=part, src=shown, issue=(TASKS / tid / "ISSUE.md").read_text())])
    return {tag: dict(diff=make(path, src, parse(r["text"])["edits"]), breaks="")}


def main():
    mode, model, *rest = sys.argv[1:]
    tag = rest.pop(0) if mode == "natural" else None

    def one(tid):
        try:
            got = designed(model, tid) if mode == "designed" else natural(model, tag, tid)
        except (ModelError, ValueError, KeyError) as e:
            return print(tid, "NO PATCH:", type(e).__name__, str(e)[:300], flush=True)
        notes = TASKS / tid / "authors.json"
        have = json.loads(notes.read_text()) if notes.exists() else {}
        for name, p in got.items():
            (TASKS / tid / "patches" / f"{name}.patch").write_text(p["diff"])
            have[name] = dict(author=model.split("/")[-1], mode=mode, claims_to_break=p["breaks"])
        notes.write_text(json.dumps(have, indent=1, sort_keys=True) + "\n")
        print(tid, sorted(got), flush=True)

    with ThreadPoolExecutor(1 if model.startswith("gguf") else 6) as ex:
        list(ex.map(one, rest or task_ids()))


if __name__ == "__main__":
    main()
