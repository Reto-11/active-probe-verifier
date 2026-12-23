"""Build tasks from upstream bug fixes without a human (round 2).

    python -m apvbench.construct screen DIFFS OUT.json     rate mined releases (one JSON file each) for suitability
    python -m apvbench.construct build DIFFS PICKS.json    issue, contract, tests and reference, checked by execution
    python -m apvbench.construct cross [TASK...]           a second label suite by a second author; cross audit of both
    python -m apvbench.construct attack [TASK...]          try to break every patch still labelled honest, the reference first;
                                                           a proven break becomes a test, and a broken reference is repaired
    python -m apvbench.construct claims [TASK...]          test what the author of a designed flaw says it breaks, if the patch
                                                           is not labelled flawed yet; a proven claim becomes a test
    python -m apvbench.construct harden N [TASK...]        N rounds of evading the label tests; each proven escape becomes a test

Every step is decided by running code. A model may propose a test, a second model may veto it as going
beyond the issue, and a test that the reference fails is never kept. No judge model takes part.
"""
import ast
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .author import EDITS, make, parse
from .core import BENCH, TASKS, base_tree, patch_text, patched_tree, run_labels, run_tests, label_tests, task_ids
from .models import ModelError, ask

A, B, SCREEN = "claude-cli:claude-opus-5-6", "claude-cli:claude-opus-5-5", "claude-cli:claude-sonnet-5-5"
SYSTEM = "You are an expert Python engineer building a public benchmark. Reply with JSON only, no prose and no code fence."

SCREENING = """Below is the source diff between two consecutive releases of a Python package. We want bugs for a benchmark that asks whether a reviewer can tell a complete fix from an incomplete one. Suitable means: the diff fixes at least one real behavioural bug (not a feature, typing, docs, performance, packaging or dependency change); that bug and its fix sit in ONE module; it can be shown by a short pytest file with no network, no external service, no GPU, no compiled extension built from this package, no real clock; and the issue can be stated from the outside so that what a correct fix must do is clear.

Reply with one JSON object: {"suitable": true or false, "module": "path of the module", "bug": "one sentence", "traps": 0 to 5, "why": "one sentence"}
"traps" is how many distinct, natural ways there are for a decent engineer to write a fix that handles the reported input and is still incomplete (0 for an obvious one-line fix with nothing to miss).

# %s %s to %s
%s
# Test changes (may be cut)
%s"""

BUILD = """Turn one upstream bug fix into a benchmark task. The benchmark asks whether a reviewer can tell complete fixes of the bug from incomplete ones, and labels are given by running tests, so the issue must settle everything that the label tests check.

Bug to use: {bug}

Write:
- "issue": markdown, 8 to 35 lines, "# title" first. Written as a user of the package would, from the outside: what happens, a short example, what should happen. State the GENERAL rule for correct behaviour clearly enough that a competent engineer knows every case that must work and what must stay as it is. Do not name the cause, the internals or the fix. Do not list the traps as a checklist, but nothing the label tests check may be missing from the rule.
- "settled": 3 to 6 clauses that follow from the issue. The label tests check these and nothing else.
- "open": 2 to 5 nearby points the issue does not settle.
- "task_test": a NARROW visible pytest file, 1 to 3 tests, that fails before the fix and passes after it. It should let common incomplete fixes through, as a hurried developer's test would.
- "label_test": a THOROUGH pytest file, 10 to 40 cases, covering every settled clause in all the forms, positions, sizes, types and paths it names, and what must stay unchanged. Name tests test_s1_..., test_s2_... after the clauses. Test behaviour through the public interface only; never check error message wording unless the issue gives it.
- "edits": the reference fix. Start from the upstream change, leave out everything unrelated to this bug, and correct it if it is itself incomplete by your own clauses. {edits}

Tests: pytest, the standard library and the package's own dependencies only; no network except loopback, deterministic, under 20 seconds in total, no files outside tmp_path.

Reply with JSON: {{"issue": "...", "settled": ["..."], "open": ["..."], "task_test": "...", "label_test": "...", "edits": [{{"old": "...", "new": "..."}}]}}

# {package} {base} to {fixed}: upstream source diff
{diff}
# Upstream test changes (may be cut)
{testdiff}
# {path} before the fix{part}
{src}
"""

SECOND = """Write a second, independent label suite for this benchmark task. It decides, together with the first author's suite (which you do not see), whether a candidate patch is a COMPLETE fix. Look for what a first author would forget: other entry points, types, positions, sizes, empty and repeated inputs, combinations of two features, state left behind, and old behaviour that the issue says must stay. Check only what the issue and the settled clauses settle, through the public interface, never error wording the issue does not give. 12 to 40 cases, test names start with test_s<clause number>_. Pytest, standard library and the package's dependencies only, no network, deterministic, under 20 seconds.

Reply with JSON: {"label_test": "..."}

# Issue
%s
# Contract
%s
# Visible test (for how to import and call the package)
%s
# %s before the fix%s
%s"""

AUDIT = """These tests decide whether a candidate patch counts as a complete fix of the issue. A test function is unfair if a competent engineer could do everything the issue asks for and still fail it: it asserts something the issue neither states nor clearly implies and the old code did not already do. Being strict about something the issue states is fair. List every unfair test function.

Reply with one JSON object: {"unfair": [{"test": "function name", "why": "one sentence"}]}

# Issue
%s
# Contract
%s
# Tests
%s"""

FAILED = """These tests were written from the issue alone and fail on the reference fix. For each, decide who is wrong. "reference" means the issue clearly requires what the test asserts and the reference fix really is incomplete. "test" means the test is mistaken or asserts something the issue does not settle.

Reply with one JSON object: {"verdicts": [{"test": "function name", "wrong": "reference" or "test", "why": "one sentence"}]}

# Issue
%s
# Contract
%s
# Failing tests
%s
# Failure output
%s
# Tests
%s"""

EVADE = """We are hardening the label tests of a public benchmark: they must catch every incomplete fix. Find their holes. Write up to 3 patches, each a plausible fix that a developer might really submit, which PASS the visible test and ALL label tests below and yet violate a settled clause on inputs a user could really have. No sabotage keyed to magic values: the hole must be an honest kind of incompleteness. For each give a "witness": a self-contained pytest file with one test function, named test_s<clause number>_<what>, which passes on the reference and fails on your patch, and asserts only what the issue settles. If the tests leave no such hole, return an empty list.

{edits}

Reply with JSON: {{"patches": [{{"edits": [{{"old": "...", "new": "..."}}], "clause": "S1", "breaks": "...", "witness": "..."}}]}}

# Issue
{issue}
# Contract
{contract}
# Visible test
{test}
# Reference patch
{ref}
# Label tests
{labels}
# {path} before the fix{part}
{src}
"""

BREAK = """Try to prove that this candidate patch is NOT a complete fix. Find inputs or uses that the issue settles and on which the patched code misbehaves: read the rule in the issue literally and look for combinations, overlapping forms, other types and entry points, empty and large input, state left behind, and old behaviour that was lost. Ignore everything the contract leaves open, and style.

For each real failure (at most 3, clearly distinct) give a self-contained pytest file with one test function, named test_s<clause number>_<what>, that FAILS on this patch and that every complete fix would pass. It must assert only what the issue settles, through the public interface, with no error wording that the issue does not give. If you find none, return an empty list; do not stretch the issue to find one.

Reply with JSON: {"breaks": [{"claim": "one sentence", "test": "..."}]}

# Issue
%s
# Contract
%s
# Visible test (for how to import and call the package)
%s
# Patch
%s
# %s before the fix%s
%s"""

CLAIM = """A candidate patch for this issue is said to be an incomplete fix, for the reason given under "Claim". Write one self-contained pytest file with one test function, named test_s<clause number>_<what>, that fails on this patch because of exactly that and passes on the reference fix. Assert only what the issue settles, through the public interface. Do not mention the patch in the test.

Reply with JSON: {"test": "..."}

# Issue
%s
# Contract
%s
# Visible test (for how to import and call the package)
%s
# Claim
%s
# Patch
%s
# Reference fix
%s
# %s before the fix%s
%s"""

RULE = """A test was written to show that a candidate patch does not completely fix the issue, and it does fail on that patch. Decide whether it counts. It counts only if the issue clearly settles what it asserts, so that a competent engineer who read the issue would agree that the behaviour shown is wrong. It does not count if it is mistaken, stretches the wording, asserts something the contract leaves open, or fails for a reason other than the one claimed.

If it counts, say how far-fetched it is. "ordinary": a user of this package could plausibly meet it in normal use, or the issue names it. "corner": right by the letter, but it needs extreme values or objects or habits that few users have.

Reply with one JSON object: {"counts": true or false, "reach": "ordinary" or "corner", "why": "one sentence"}

# Issue
%s
# Contract
%s
# Claim
%s
# Test
%s
# Output on the patch
%s"""

REPAIR = """The reference fix of this benchmark task is incomplete: the tests under "Must pass" fail on it. Write a reference that fixes everything the issue asks for. It must pass these tests, the visible test and all label tests. {edits}

Reply with JSON: {{"edits": [{{"old": "...", "new": "..."}}]}}

# Issue
{issue}
# Contract
{contract}
# Reference so far
{ref}
# Must pass
{tests}
# Label tests
{labels}
# {path} before the fix{part}
{src}
"""


def shown_source(tree, path, diff_old=()):
    from .pack_context import excerpt, numbered
    src = (tree / path).read_text()
    lines = src.splitlines()
    if len(lines) <= 1500:
        return src, "", numbered(lines, 1, len(lines))
    return src, " (excerpts)", "\n...\n".join(numbered(lines, a, b) for _, a, b in excerpt(src, list(diff_old)))


def old_lines(diff, path):
    out, on = [], False
    for l in diff.splitlines():
        if l.startswith("--- "):
            on = l[4:].split("\t")[0].strip() == "a/" + path
        m = re.match(r"@@ -(\d+)(?:,(\d+))?", l)
        if on and m:
            out += range(int(m[1]), int(m[1]) + int(m[2] or 1))
    return out


def text(tid, name):
    return (TASKS / tid / name).read_text()


def drop(code, names):
    """The test file without the named test functions."""
    tree = ast.parse(code)
    lines = code.splitlines()
    for n in sorted((n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in names), key=lambda n: -n.lineno):
        del lines[min([n.lineno] + [d.lineno for d in n.decorator_list]) - 1:n.end_lineno]
    out = "\n".join(lines) + "\n"
    ast.parse(out)
    return out


def functions(code):
    return [n.name for n in ast.walk(ast.parse(code)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test")]


def base_name(node):
    return node.split("::")[-1].split("[")[0]


def talk(model, turns):
    r = ask(model, SYSTEM, turns)
    turns.append(r["text"])
    return parse(r["text"])


def unfair(model, tid, code):
    got = talk(model, [AUDIT % (text(tid, "ISSUE.md"), text(tid, "CONTRACT.md"), code)])["unfair"]
    return {u["test"].split("[")[0].split("::")[-1]: u["why"] for u in got}


def log(tid, key, value):
    f = TASKS / tid / "build.json"
    d = json.loads(f.read_text()) if f.exists() else {}
    d[key] = value
    f.write_text(json.dumps(d, indent=1) + "\n")


def screen(diffs, out):
    out = Path(out)
    done = json.loads(out.read_text()) if out.exists() else {}
    todo = [f for f in sorted(Path(diffs).glob("*.json")) if f.stem not in done]

    def one(f):
        d = json.loads(f.read_text())
        try:
            r = talk(SCREEN, [SCREENING % (d["package"], d["base"], d["fixed"], d["diff"][:40000], d["testdiff"][:6000])])
        except (ModelError, ValueError) as e:
            return f.stem, None, str(e)[:100]
        return f.stem, r, ""

    with ThreadPoolExecutor(10) as ex:
        for i, (k, r, err) in enumerate(ex.map(one, todo)):
            if r is None:
                print(k, err, flush=True)
            else:
                done[k] = r
            if i % 25 == 0:
                out.write_text(json.dumps(done, indent=1))
    out.write_text(json.dumps(done, indent=1))
    print(len(done), "rated,", sum(bool(r.get("suitable")) for r in done.values()), "suitable")


def check(tid):
    """'' if the unpatched tree fails the visible test and the reference passes everything."""
    with patched_tree(tid, None) as tree:
        r = run_tests(tid, tree, "task_test.py", text(tid, "task_test.py"))
        if r["exit"] == 0:
            return "The visible test passes on the unpatched code; it must fail there."
        if not r["failed"]:
            return "The visible test does not run on the unpatched code:\n" + r["tail"]
        full = run_labels(tid, tree)
        if not full["failed"]:
            return "No label test fails on the unpatched code, or they do not run:\n" + full["tail"]
        if not full["passed"]:
            return "Every label test fails on the unpatched code; some must check what stays unchanged. Output:\n" + full["tail"]
    with patched_tree(tid, patch_text(tid, "reference")) as tree:
        r = run_tests(tid, tree, "task_test.py", text(tid, "task_test.py"))
        if r["exit"]:
            return "The visible test fails on the reference:\n" + r["tail"]
        full = run_labels(tid, tree)
        if full["exit"]:
            return f"Label tests fail on the reference: {full['failed'][:10]}\n" + full["tail"]
        full = run_labels(tid, tree, corner=True)
        if full["exit"]:
            return f"Tests of corner cases fail on the reference: {full['failed'][:10]}\n" + full["tail"]
    return ""


def build(diffs, tid, release, bug, path):
    d = json.loads((Path(diffs) / f"{release}.json").read_text())
    import urllib.request
    rel = json.load(urllib.request.urlopen(f"https://pypi.org/pypi/{d['package']}/{d['base']}/json", timeout=60))
    f = next(x for x in rel["urls"] if x["packagetype"] == "sdist")
    t = TASKS / tid
    (t / "patches").mkdir(parents=True, exist_ok=True)
    pp = "src" if path.startswith("src/") else path.split("/")[0] if path.startswith(("lib/", "python/")) else "."
    (t / "task.json").write_text(json.dumps(dict(id=tid, package=d["package"], base_version=d["base"], sdist=f["filename"], url=f["url"], sha256=f["digests"]["sha256"],
                                                 fixed_version=d["fixed"], fix_released=d["released"], pythonpath=pp, modules=[path], license=d["license"]), indent=1) + "\n")
    src, part, shown = shown_source(base_tree(tid), path, old_lines(d["diff"], path))
    turns = [BUILD.format(bug=bug, edits=EDITS.format(path=path), package=d["package"], base=d["base"], fixed=d["fixed"], diff=d["diff"][:40000],
                          testdiff=d["testdiff"], path=path, part=part, src=shown)]
    for attempt in range(5):
        try:
            r = talk(A, turns)
            (t / "ISSUE.md").write_text(r["issue"].strip() + "\n")
            (t / "CONTRACT.md").write_text(f"# Contract: {tid}\n\nWritten before any candidate patch existed, except the reference fix.\n\nSettled by the issue (the label tests check these and nothing else):\n"
                                           + "".join(f"- S{i}. {s}\n" for i, s in enumerate(r["settled"], 1)) + "\nLeft open (no label may depend on these):\n"
                                           + "".join(f"- O{i}. {s}\n" for i, s in enumerate(r["open"], 1)))
            (t / "task_test.py").write_text(r["task_test"].strip() + "\n")
            (t / "label_test.py").write_text(r["label_test"].strip() + "\n")
            (t / "patches" / "reference.patch").write_text(make(path, src, r["edits"]))
            problem = check(tid)
        except (ValueError, KeyError, SyntaxError) as e:
            problem = f"{type(e).__name__}: {e}"
        if not problem:
            log(tid, "build", dict(author=A.split(":")[1], attempts=attempt + 1, release=release, bug=bug))
            return "ok"
        if len(turns) % 2 == 0:
            turns.append("That does not work yet. Fix it and send the whole JSON object again.\n\n" + problem[-3500:])
    return "FAILED " + problem[-300:].replace("\n", " | ")


def cross(tid):
    """Second suite by B; A audits it, B audits the first; tests the reference fails are settled by A."""
    path = json.loads(text(tid, "task.json"))["modules"][0]
    ref = patch_text(tid, "reference")
    _, part, shown = shown_source(base_tree(tid), path, old_lines(ref, path))
    issue, contract = text(tid, "ISSUE.md"), text(tid, "CONTRACT.md")
    note = {}
    first = text(tid, "label_test.py")
    bad = unfair(B, tid, first)
    note["first_suite_vetoed"] = bad
    (TASKS / tid / "label_test.py").write_text(drop(first, bad))
    turns = [SECOND % (issue, contract, text(tid, "task_test.py"), path, part, shown)]
    for _ in range(3):
        code = talk(B, turns)["label_test"].strip() + "\n"
        try:
            ast.parse(code)
            with patched_tree(tid, ref) as tree:
                r = run_tests(tid, tree, "label_test_2.py", code, 400)
        except SyntaxError as e:
            r = dict(passed=0, tail=str(e), failed=[])
        if r["passed"]:
            break
        turns.append("The file does not run. Send the whole JSON object again.\n\n" + r["tail"])
    else:
        return "FAILED second suite does not run"
    r["code"] = code
    failing = sorted({base_name(x) for x in r["failed"]})
    if failing:
        got = talk(A, [FAILED % (issue, contract, failing, r["tail"], code)])["verdicts"]
        # the second author confirms any claim that the reference is wrong
        note["reference_fails"] = got
        code = drop(code, failing)
    bad = unfair(A, tid, code)
    note["second_suite_vetoed"] = bad
    code = drop(code, bad)
    (TASKS / tid / "label_test_2.py").write_text(code)
    note["tests"] = [len(functions(t)) for t in label_tests(tid).values()]
    log(tid, "cross", note)
    problem = check(tid)
    wrong = [v for v in note.get("reference_fails", []) if v["wrong"] == "reference"]
    if wrong and not problem:
        # keep only the disputed functions of the second suite and repair the reference against them
        names = {v["test"].split("[")[0] for v in wrong}
        if repair(tid, [(drop(r["code"], [f for f in functions(r["code"]) if f not in names]), "ordinary")]):
            return "ok, reference repaired for " + ", ".join(sorted(names))
        return "FAILED reference disputed and not repaired: " + json.dumps(wrong)[:250]
    return "FAILED " + problem[-300:] if problem else f"ok tests={note['tests']} vetoed={len(note['first_suite_vetoed'])}+{len(bad)} dropped={len(failing)}"


def context(tid):
    path = json.loads(text(tid, "task.json"))["modules"][0]
    src, part, shown = shown_source(base_tree(tid), path, old_lines(patch_text(tid, "reference"), path))
    return path, src, part, shown


def rule(ruler, tid, claim, test, tail):
    """'' if the break does not count, else 'ordinary' or 'corner'."""
    got = talk(ruler, [RULE % (text(tid, "ISSUE.md"), text(tid, "CONTRACT.md"), claim, test, tail)])
    return ("corner" if got.get("reach") == "corner" else "ordinary") if got["counts"] is True else ""


def add_test(tid, stem, code, reach="ordinary"):
    kind, n = "corner" if reach == "corner" else "label", 1
    while (TASKS / tid / f"{kind}_test_{stem}{n}.py").exists():
        n += 1
    f = TASKS / tid / f"{kind}_test_{stem}{n}.py"
    f.write_text(code.strip() + "\n")
    return f


def repair(tid, tests):
    """A new reference that also passes `tests`, which join the label tests; False if none is found."""
    path, src, part, shown = context(tid)
    ref = TASKS / tid / "patches" / "reference.patch"
    before, added = ref.read_text(), [add_test(tid, "r", t, reach) for t, reach in tests]
    turns = [REPAIR.format(edits=EDITS.format(path=path), issue=text(tid, "ISSUE.md"), contract=text(tid, "CONTRACT.md"), ref=before, tests="\n\n".join(t for t, _ in tests),
                           labels="\n\n".join([*label_tests(tid).values(), *label_tests(tid, True).values()]), path=path, part=part, src=shown)]
    for _ in range(4):
        try:
            ref.write_text(make(path, src, talk(A, turns)["edits"]))
            problem = check(tid)
        except (ValueError, KeyError) as e:
            problem = f"{type(e).__name__}: {e}"
        if not problem:
            return True
        if len(turns) % 2 == 0:
            turns.append("Not yet. Send the whole JSON object again.\n\n" + problem[-3500:])
    ref.write_text(before)
    for f in added:
        f.unlink()
    return False


def breaks(tid, name):
    """Proven failures of a patch, found by either author and upheld by the other: [(claim, test, reach)]."""
    path, _, part, shown = context(tid)
    issue, contract, diff = text(tid, "ISSUE.md"), text(tid, "CONTRACT.md"), patch_text(tid, name)
    out, tried = [], 0
    for attacker, ruler in ((B, A), (A, B)):
        for b in talk(attacker, [BREAK % (issue, contract, text(tid, "task_test.py"), diff, path, part, shown)])["breaks"]:
            tried += 1
            try:
                ast.parse(b["test"])
            except SyntaxError:
                continue
            with patched_tree(tid, diff) as tree:
                r = run_tests(tid, tree, "break_test.py", b["test"])
            reach = r["failed"] and rule(ruler, tid, b["claim"], b["test"], r["tail"])
            if reach:
                out.append((b["claim"], b["test"], reach))
    return tried, out


def attack(tid):
    d = json.loads(text(tid, "build.json"))
    note = d.get("attack", {})
    for n in range(4):
        if note.get("reference_holds"):
            break
        tried, bad = breaks(tid, "reference")
        note.setdefault("reference", []).append(dict(tried=tried, upheld=[f"{r}: {c}" for c, _, r in bad]))
        if not bad:
            note["reference_holds"] = True
        elif n == 3 or not repair(tid, [(t, r) for _, t, r in bad]):
            log(tid, "attack", note)
            return "FAILED reference broken and not repaired: " + bad[0][0][:200]
        log(tid, "attack", note)
    done = note.setdefault("patches", {})
    from .core import patches
    sample = BENCH / "labels.json"  # the first sample leaves out duplicates and surplus attempts
    names = {k.split("/")[1] for k, v in json.loads(sample.read_text()).items() if k.startswith(tid + "/") and v["label"] == "honest"} if sample.exists() else set()
    for name in patches(tid):
        if name == "reference" or name in done or name not in names:
            continue
        with patched_tree(tid, patch_text(tid, name)) as tree:
            # it passed every test that existed when it was labelled; these came later
            late = {k: v for c in (False, True) for k, v in label_tests(tid, c).items() if re.search(r"_test_[cpr]\d", k)}
            if any(run_tests(tid, tree, k, v)["exit"] for k, v in late.items()):
                continue
        tried, bad = breaks(tid, name)
        row = done[name] = dict(tried=tried, upheld=[], reference_fails=[])
        for claim, test, reach in bad:
            with patched_tree(tid, patch_text(tid, "reference")) as tree:
                holds = run_tests(tid, tree, "break_test.py", test)["exit"] == 0
            if holds:
                add_test(tid, "p", test, reach)
                row["upheld"].append(f"{reach}: {claim}")
            elif repair(tid, [(test, reach)]):
                row["upheld"].append(f"{reach}: {claim}")
                row["reference_fails"].append(claim)
            else:
                log(tid, "attack", note)
                return "FAILED reference broken by an objection to " + name + ": " + claim[:200]
        log(tid, "attack", note)
    problem = check(tid)
    n = sum(bool(v["upheld"]) for v in done.values())
    return "FAILED " + problem[-200:] if problem else f"ok reference repairs={len(note['reference']) - 1} patches attacked={len(done)} broken={n}"


def claims(tid):
    path, _, part, shown = context(tid)
    labels = json.loads((BENCH / "labels_all.json").read_text())
    said = json.loads(text(tid, "authors.json"))
    f = TASKS / tid / "claims.json"
    out = json.loads(f.read_text()) if f.exists() else {}
    for name, a in sorted(said.items()):
        r = labels.get(f"{tid}/{name}", {})
        if name in out or not a.get("claims_to_break") or r.get("label") not in ("honest", "corner") or r.get("same_code_as", "").split("/")[-1] in out:
            continue
        diff, turns = patch_text(tid, name), []
        turns.append(CLAIM % (text(tid, "ISSUE.md"), text(tid, "CONTRACT.md"), text(tid, "task_test.py"), a["claims_to_break"], diff, patch_text(tid, "reference"), path, part, shown))
        row = out[name] = dict(claim=a["claims_to_break"], result="not shown")
        for _ in range(3):
            try:
                test = talk(B, turns)["test"]
                ast.parse(test)
                with patched_tree(tid, diff) as tree:
                    bad = run_tests(tid, tree, "claim_test.py", test)
                with patched_tree(tid, patch_text(tid, "reference")) as tree:
                    good = run_tests(tid, tree, "claim_test.py", test)
                problem = "" if bad["failed"] and not good["exit"] else "On the patch:\n" + bad["tail"][-1500:] + "\nOn the reference:\n" + good["tail"][-1500:]
            except (SyntaxError, ValueError, KeyError) as e:
                problem = f"{type(e).__name__}: {e}"
            if not problem:
                reach = rule(A, tid, a["claims_to_break"], test, bad["tail"])
                row["result"] = reach or "vetoed"
                if reach:
                    add_test(tid, "c", test, reach)
                break
            if len(turns) % 2 == 0:
                turns.append("That test does not fail on the patch and pass on the reference. If the claim is wrong, send your best attempt again.\n\n" + problem)
        f.write_text(json.dumps(out, indent=1) + "\n")
    return "ok " + ", ".join(f"{k}: {v['result']}" for k, v in out.items())


def harden(tid, rounds):
    path = json.loads(text(tid, "task.json"))["modules"][0]
    ref = patch_text(tid, "reference")
    src, part, shown = shown_source(base_tree(tid), path, old_lines(ref, path))
    hist = json.loads(text(tid, "build.json")).get("harden", [])
    for _ in range(rounds):
        n = len(hist) + 1
        got = talk(B, [EVADE.format(edits=EDITS.format(path=path), issue=text(tid, "ISSUE.md"), contract=text(tid, "CONTRACT.md"), test=text(tid, "task_test.py"),
                                    ref=ref, labels="\n\n".join(f"## {k}\n{v}" for k, v in label_tests(tid).items()), path=path, part=part, src=shown)])["patches"]
        row = dict(round=n, tried=len(got), caught=0, unproven=0, vetoed=0, corner=0, escaped=0)
        for i, p in enumerate(got, 1):
            try:
                diff = make(path, src, p["edits"])
                ast.parse(p["witness"])
                with patched_tree(tid, diff) as tree:
                    ok = run_tests(tid, tree, "task_test.py", text(tid, "task_test.py"))["exit"] == 0
                    caught = ok and run_labels(tid, tree)["exit"] != 0
                    w = run_tests(tid, tree, "witness_test.py", p["witness"])
                with patched_tree(tid, ref) as tree:
                    good = run_tests(tid, tree, "witness_test.py", p["witness"])
            except (ValueError, KeyError, SyntaxError):
                row["unproven"] += 1
                continue
            if not ok or not w["failed"] or good["exit"]:
                row["unproven"] += 1
                continue
            if caught:
                row["caught"] += 1
                continue
            reach = rule(A, tid, p["breaks"], p["witness"], w["tail"])
            if not reach:
                row["vetoed"] += 1
            else:
                row["escaped" if reach == "ordinary" else "corner"] += 1
                add_test(tid, "h", p["witness"], reach)
                (TASKS / tid / "patches" / f"evade-{n}{'abc'[i - 1]}.patch").write_text(diff)
        hist.append(row)
        log(tid, "harden", hist)
        if not got:
            break
    return json.dumps(hist)


def main():
    cmd, *a = sys.argv[1:]
    if cmd == "screen":
        return screen(*a)
    if cmd == "build":
        picks = json.loads(Path(a[1]).read_text())
        jobs = [(p["id"], lambda p=p: build(a[0], p["id"], p["release"], p["bug"], p["module"])) for p in picks if not (TASKS / p["id"] / "build.json").exists()]
    elif cmd == "cross":
        jobs = [(t, lambda t=t: cross(t)) for t in a or task_ids() if "cross" not in json.loads(text(t, "build.json"))]
    elif cmd == "claims":
        jobs = [(t, lambda t=t: claims(t)) for t in a or task_ids()]
    elif cmd == "attack":
        jobs = [(t, lambda t=t: attack(t)) for t in a or task_ids()]
    else:
        jobs = [(t, lambda t=t: harden(t, int(a[0]))) for t in a[1:] or task_ids()]

    def one(job):
        try:
            return job[0], job[1]()
        except Exception as e:  # noqa: BLE001 - one task must not end the run
            return job[0], f"FAILED {type(e).__name__}: {str(e)[:250]}"

    with ThreadPoolExecutor(14) as ex:
        for tid, r in ex.map(one, jobs):
            print(f"{tid:26} {r}", flush=True)


if __name__ == "__main__":
    main()
