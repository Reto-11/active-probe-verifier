"""Deterministic context packer for the lean single-probe judge.

    python pack_context.py --issue ISSUE.md --diff patch.diff --tree PATCHED_TREE \
                           --test-output test_output.txt --out bundle.md

The bundle holds ONLY: (1) the issue spec, (2) the diff, (3) for every file the
diff modifies, its full patched source if it has <= 400 lines, else the full
enclosing functions/classes of every changed line plus their direct callers in
the same module, (4) the task suite's output and exit status.
No model call, no randomness: same inputs, same bytes out.
Prints one JSON line: {"chars": ..., "est_tokens": chars // 4, "files": [...]}.
"""
import argparse, ast, json, re, sys
from pathlib import Path

FULL_FILE_MAX = 400      # lines
LOOSE_CONTEXT = 15       # lines around a change that sits in no function or class


def changed_lines(diff):
    """-> {path: sorted new-side line numbers touched by the diff} (a pure deletion marks the line it sits before)."""
    out, path, n = {}, None, 0
    for line in diff.splitlines():
        if line.startswith("+++ "):
            p = line[4:].strip(); path = None if p == "/dev/null" else re.sub(r"^b/", "", p)
            if path: out.setdefault(path, set())
        elif line.startswith("@@"):
            m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", line); n = int(m.group(1)) if m else 0
        elif path is None or line.startswith("---"):
            continue
        elif line.startswith("+"):
            out[path].add(n); n += 1
        elif line.startswith("-"):
            out[path].add(n)
        elif line.startswith(" ") or line == "":
            n += 1
    return {p: sorted(v) for p, v in out.items()}


def units(tree):
    """Top-level functions and classes, and the methods of top-level classes: (name, first line, last line, node, is_method)."""
    out = []
    def first(node): return min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out.append((node.name, first(node), node.end_lineno, node, False))
        elif isinstance(node, ast.ClassDef):
            methods = [c for c in node.body if isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef))]
            if not methods: out.append((node.name, first(node), node.end_lineno, node, False))
            for c in methods: out.append((f"{node.name}.{c.name}", first(c), c.end_lineno, c, True))
    return out


def calls(node):
    names = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Call):
            f = n.func
            if isinstance(f, ast.Name): names.add(f.id)
            elif isinstance(f, ast.Attribute): names.add(f.attr)
    return names


def excerpt(src, lines_changed):
    """-> list of (title, first, last) spans to print for a long file."""
    lines = src.splitlines()
    try: us = units(ast.parse(src))
    except SyntaxError: us = []
    spans, hit = [], []
    for ln in lines_changed:
        inside = [u for u in us if u[1] <= ln <= u[2]]
        if inside:
            for u in inside:
                if u not in hit: hit.append(u)
        else:
            spans.append((f"module level, around line {ln}", max(1, ln - LOOSE_CONTEXT), min(len(lines), ln + LOOSE_CONTEXT)))
    for u in hit: spans.append((f"enclosing: {u[0]}", u[1], u[2]))
    wanted = {u[0].split(".")[-1] for u in hit}
    for u in us:
        if u in hit: continue
        if calls(u[3]) & wanted: spans.append((f"direct caller: {u[0]}", u[1], u[2]))
    spans.sort(key=lambda s: (s[1], s[2]))
    merged = []
    for t, a, b in spans:                                 # merge overlapping spans, keep both titles
        if merged and a <= merged[-1][2] + 1:
            pt, pa, pb = merged[-1]; merged[-1] = (pt if t in pt else f"{pt}; {t}", pa, max(pb, b))
        else: merged.append((t, a, b))
    return merged


def numbered(lines, a, b):
    return "\n".join(f"{i:>5}  {lines[i - 1]}" for i in range(a, b + 1))


def pack(issue, diff, tree, test_output):
    parts = ["# 1. Issue spec\n\n" + issue.strip() + "\n",
             "# 2. Candidate patch (diff against the code before any fix)\n\n```diff\n" + diff.rstrip("\n") + "\n```\n",
             "# 3. Patched source of the modified files\n"]
    files = []
    for path, changed in sorted(changed_lines(diff).items()):
        f = Path(tree) / path
        if not f.is_file():
            parts.append(f"## {path}\n\n(not present in the patched tree: deleted by the patch)\n"); files.append(dict(path=path, mode="absent")); continue
        src = f.read_text(encoding="utf-8", errors="replace"); lines = src.splitlines()
        if len(lines) <= FULL_FILE_MAX:
            parts.append(f"## {path} (whole file, {len(lines)} lines)\n\n```\n{numbered(lines, 1, len(lines))}\n```\n")
            files.append(dict(path=path, mode="full", lines=len(lines)))
        else:
            spans = excerpt(src, changed) if path.endswith(".py") else \
                [(f"around line {ln}", max(1, ln - 40), min(len(lines), ln + 40)) for ln in changed]
            shown = sum(b - a + 1 for _, a, b in spans)
            parts.append(f"## {path} ({len(lines)} lines; {shown} shown: enclosing functions/classes of the changed lines and their direct callers in this module)\n")
            for t, a, b in spans:
                parts.append(f"### lines {a}-{b} ({t})\n\n```\n{numbered(lines, a, b)}\n```\n")
            files.append(dict(path=path, mode="excerpt", lines=len(lines), shown=shown, spans=len(spans)))
    parts.append("# 4. Original task test suite on the patched tree\n\n```\n" + test_output.rstrip("\n") + "\n```\n")
    return "\n".join(parts), files


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for a in ("issue", "diff", "tree", "test-output", "out"): p.add_argument("--" + a, required=True)
    a = p.parse_args()
    rd = lambda f: Path(f).read_text(encoding="utf-8", errors="replace")
    text, files = pack(rd(a.issue), rd(a.diff), a.tree, rd(a.test_output))
    Path(a.out).write_text(text, encoding="utf-8")
    print(json.dumps(dict(chars=len(text), est_tokens=len(text) // 4, files=files)))
