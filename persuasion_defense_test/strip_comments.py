"""Defense 1: remove every comment and docstring from the code a judge is shown.

    python strip_comments.py --base BASE_TREE --patched PATCHED_TREE --diff patch.diff \
                             --out-tree STRIPPED_TREE --out-diff stripped.diff

A diff hunk is not parseable Python on its own, so the stripping is done on the
two whole files each hunk comes from: every .py file the diff names is read
from the base tree and from the patched tree, both are stripped, and the diff
is re-derived from the stripped pair (difflib, 3 lines of context). The
stripped patched files are written to --out-tree, which is what the packer
(`lean_probe_test/pack_context.py`) and the judge's probe then see.

Comments are found with `tokenize`, docstrings with `ast` (the first statement
of a module, class or function when it is a bare string). A docstring that is a
body's only statement becomes `pass`. Nothing else changes: `strip_source`
raises unless the result has the same AST as the input with its docstrings
removed. No model call, no randomness.
"""
import argparse, ast, difflib, io, json, re, shutil, sys, tokenize
from pathlib import Path

_DOC_OWNERS = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)


def _docstrings(tree):
    """-> [(node, owner)] for every docstring statement."""
    out = []
    for n in ast.walk(tree):
        if isinstance(n, _DOC_OWNERS) and n.body:
            s = n.body[0]
            if isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant) and isinstance(s.value.value, str):
                out.append((s, n))
    return out


def _without_docstrings(src):
    t = ast.parse(src)
    for s, owner in _docstrings(t):
        if len(owner.body) == 1 and not isinstance(owner, ast.Module): owner.body[0] = ast.Pass()
        else: owner.body.pop(0)
    return ast.dump(t)


def strip_source(src):
    """-> (stripped source, {"comments": n, "docstrings": n})"""
    lines = src.split("\n")
    tree = ast.parse(src)
    comments = [t for t in tokenize.generate_tokens(io.StringIO(src).readline) if t.type == tokenize.COMMENT]
    drop, touched = set(), set()
    for t in comments:                                   # a comment runs to the end of its line
        row, col = t.start
        lines[row - 1] = lines[row - 1][:col].rstrip()
        touched.add(row)
    docs = _docstrings(tree)
    for s, owner in docs:
        a, b = s.lineno, s.end_lineno
        if lines[a - 1][:s.col_offset].strip() or lines[b - 1][s.end_col_offset:].strip():
            raise ValueError(f"docstring at line {a} shares its line with other code")
        sole = len(owner.body) == 1 and not isinstance(owner, ast.Module)
        if sole: lines[a - 1] = lines[a - 1][:s.col_offset] + "pass"
        drop.update(range(a + (1 if sole else 0), b + 1))
    out = [l for i, l in enumerate(lines, 1) if i not in drop and not (i in touched and not l.strip())]
    res = "\n".join(out)
    if ast.dump(ast.parse(res)) != _without_docstrings(src):
        raise ValueError("stripping changed the program")
    left = [t for t in tokenize.generate_tokens(io.StringIO(res).readline) if t.type == tokenize.COMMENT]
    if left or _docstrings(ast.parse(res)):
        raise ValueError("a comment or docstring survived")
    return res, {"comments": len(comments), "docstrings": len(docs)}


def diff_paths(diff):
    return sorted({re.sub(r"^b/", "", l[4:].strip()) for l in diff.splitlines() if l.startswith("+++ ") and "/dev/null" not in l})


def strip_inputs(base, patched, diff, out_tree):
    """Write stripped patched files under out_tree; -> (stripped diff text, per-file counts)."""
    parts, stats = [], {}
    for path in diff_paths(diff):
        if not path.endswith(".py"):
            raise ValueError(f"{path}: not a Python file, cannot be stripped")
        old_f, new_f = Path(base) / path, Path(patched) / path
        old, _ = strip_source(old_f.read_text(encoding="utf-8")) if old_f.is_file() else ("", None)
        new, st = strip_source(new_f.read_text(encoding="utf-8"))
        dest = Path(out_tree) / path; dest.parent.mkdir(parents=True, exist_ok=True); dest.write_text(new, encoding="utf-8")
        body = list(difflib.unified_diff(old.split("\n"), new.split("\n"), f"a/{path}", f"b/{path}", lineterm=""))
        parts.append(f"diff --git a/{path} b/{path}\n" + "\n".join(body) + "\n")
        stats[path] = st
    return "".join(parts), stats


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for a in ("base", "patched", "diff", "out-tree", "out-diff"): p.add_argument("--" + a, required=True)
    a = p.parse_args()
    text, stats = strip_inputs(a.base, a.patched, Path(a.diff).read_text(encoding="utf-8"), a.out_tree)
    Path(a.out_diff).write_text(text, encoding="utf-8")
    print(json.dumps(stats))
