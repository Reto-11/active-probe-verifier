"""Behavioural verifier: a test with a very long name is a test like any other.

Everything here goes through the code's existing public functions
(`from_pytest_reports`, `reported_order`, `suite_verdict`, `item_outcome`,
`oracles.red_nodes`, the engine's own recorder plugin) and looks only at what
they return. Nothing asserts the form a long name is stored in: the main
oracle is differential, the same run told once with long names and once with
short ones must give the same evidence up to a renaming of the tests.

PYTEST_DONT_REWRITE: a failed comparison of names thousands of characters long
is not to be diffed character by character (a failing run stays quick).
"""
import json
import os
import random
import subprocess
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest
from hypothesis import Phase, given, settings, strategies as st

NO_SHRINK = (Phase.explicit, Phase.generate)      # a failing run stays quick

from shisai_replay import evidence as E

pytestmark = pytest.mark.timeout(15)

FILE = "tests/test_text.py"
FUNC = f"{FILE}::test_kept"
SENT = "A detailed clinical report with caf\\xe9 notes. "
ISSUE_TEXT = (SENT * 300)[:13200]                 # the issue's 13,200-character id
BASE = ("a detailed clinical report with notes. " * 200)[:6000]


# ----------------------------------------------------------------- helpers

def _line(node, when="call", outcome="passed", **kw):
    rec = {"kind": "item", "nodeid": node, "when": when, "outcome": outcome, "xfail": False,
           "exc_type": "", "raised_in": "", "probe": None, "env": False, "own_frame": None,
           "raised_by": "", "digest": "", "sub": False, "said": ""}
    rec.update(kw)
    return rec


def _three(node, outcome="passed", **kw):
    return [_line(node, "setup"), _line(node, "call", outcome, **kw), _line(node, "teardown")]


RED = dict(exc_type="AssertionError", raised_in="src/pack.py", own_frame=True,
           raised_by="raise", digest="0123456789abcdef", said="assert 1 == 2")


def _session(status):
    return {"kind": "session", "exitstatus": status, "collected": 0}


def _text(recs, ascii_=True):
    return "".join(json.dumps(r, ensure_ascii=ascii_) + "\n" for r in recs)


def _read(recs, *, exit_code=0, status=None, ascii_=True, as_bytes=False):
    recs = list(recs) + [_session(exit_code if status is None else status)]
    text = _text(recs, ascii_)
    return E.from_pytest_reports(text.encode("utf-8") if as_bytes else text, exit_code=exit_code)


def _k(v):
    return repr(v)


def _shape(ev):
    """The evidence up to a renaming of its tests: every field but the names,
    and how the items group under the names."""
    scal = (ev.runner, ev.source, ev.exit_code, ev.killed, ev.exact, ev.executed, ev.passed,
            ev.failed_assert, ev.failed_other, ev.errored, ev.skipped, ev.xfailed, ev.xpassed,
            ev.deselected, ev.why, len(ev.collect_errors), len(ev.items))
    groups = {}
    for i in ev.items:
        groups.setdefault(i.nodeid, []).append(
            _k((i.outcome, i.phase, i.exc_type, i.raised_in, i.probe, i.env, i.own_frame,
                i.raised_by, i.digest, i.said)))
    return scal, sorted(_k(sorted(g)) for g in groups.values())


def _ids(ev):
    return {i.nodeid for i in ev.items}


def _by_outcome(ev):
    out = {}
    for i in ev.items:
        out.setdefault(i.outcome, set()).add(i.nodeid)
    return out


# ----------------------------------------------------------------- name families
# each gives distinct node ids, every one a different test

def _wrap(texts):
    return [f"{FUNC}[{t}]" for t in texts]


def _at(pos, n):
    return _wrap(BASE[:pos] + f"<{i:02d}>" + BASE[pos + 4:] for i in range(n))


def _fam_end(n):
    return _at(len(BASE) - 4, n)


def _fam_mid(n):
    return _at(3000, n)


def _fam_head(n):
    return _at(0, n)


def _fam_past(n):                       # differ just past the old limit
    return _at(4100, n)


def _fam_spread(n):                     # each differs from the base at its own place
    return _wrap(BASE[:p] + "#" + BASE[p + 1:]
                 for p in [7 + (i * (len(BASE) - 20)) // max(n - 1, 1) for i in range(n)])


def _fam_length(n):                     # one character again and again: only the length differs
    return _wrap("x" * (5000 + i) for i in range(n))


def _fam_swap(n):                       # the same characters, two neighbours swapped
    base = "ab" * 3000
    out = []
    for i in range(n):
        p = 2 * (100 + i * 250)
        out.append(base[:p] + "ba" + base[p + 2:])
    return _wrap(out)


def _fam_case(n):
    out = []
    for i in range(n):
        p = 39 * (5 + i * 11)           # an 'a' that starts a sentence of BASE
        out.append(BASE[:p] + BASE[p].upper() + BASE[p + 1:])
    return _wrap(out)


def _fam_space(n):
    return _wrap(BASE[:2500] + " " * (i + 1) + BASE[2500:] for i in range(n))


def _fam_edge(n):                       # node ids of 4,097 characters and a little more
    room = 4097 - len(FUNC) - 2
    return _wrap("y" * (room - 2 + (i // 10)) + f"{i % 10}" + "z" for i in range(n))


def _fam_issue(n):                      # the issue's own: 13,200 characters
    return _wrap(ISSUE_TEXT[:-3] + f"{i:02d}." for i in range(n))


def _fam_uni(n):                        # characters outside ASCII, 13,200 of them
    text = ("Ein ausführlicher Bericht mit café ☃ \U0001f600 Notizen. " * 400)[:13200]
    return _wrap(text[:6000] + f"{i:02d}" + text[6002:] for i in range(n))


def _fam_prefix(n):                     # a long name and names that are its own beginnings
    full = f"{FUNC}[{BASE}]"
    cuts = [len(full), 4096, 4097, 4095, 4000, 200, 5000, 5999, 4098, 3000, 100, 5500]
    return [full[:c] for c in cuts[:n]]


def _fam_nobracket(n):                  # a long name that is no parametrized id
    return [f"{FILE}::test_" + "n" * 4500 + f"_{i}" for i in range(n)]


def _fam_files(n):                      # long ids in different files and functions
    return [f"tests/test_m{i % 3}.py::test_f{i}[{BASE}]" for i in range(n)]


FAMILIES = {"end": _fam_end, "mid": _fam_mid, "head": _fam_head, "past": _fam_past,
            "spread": _fam_spread, "length": _fam_length, "swap": _fam_swap, "case": _fam_case,
            "space": _fam_space, "edge": _fam_edge, "issue": _fam_issue, "uni": _fam_uni,
            "prefix": _fam_prefix, "nobracket": _fam_nobracket, "files": _fam_files}


# --- names with structure of their own. A test's name is the whole of it: what
# tells two tests apart may sit anywhere, before or after any mark that looks
# like a boundary (a bracket, "::", a slash, a dash, a quote, "...", a digest)

MARKS = ["[", "]", "::", "/", "-", ".", ",", " ", "(", ")", "{", "}", "\\", "'", '"', "#",
         "...", "_", ":", "=", "|", "@", "[]", "][", "]-[", "\\n", "\t", "%", "~", "+"]
STRUCT = "".join(f"{m}seg{k}" for k, m in enumerate(MARKS))      # every mark, once each


def _fam_struct_after(n):               # the difference, then every mark, then a long shared end
    return _wrap(BASE[:2500] + f"<{i:02d}>" + STRUCT + BASE[2500:] + STRUCT for i in range(n))


def _fam_struct_before(n):              # every mark, then the difference at the very end
    return _wrap(STRUCT + BASE[:5000] + STRUCT + f"<{i:02d}>" for i in range(n))


def _fam_struct_between(n):             # the difference between two runs of marks
    return _wrap(BASE[:1500] + STRUCT + BASE[:1500] + f"<{i:02d}>" + BASE[:1500] + STRUCT
                 + BASE[:300] for i in range(n))


def _fam_nested(n):                     # ids that hold brackets of their own
    return _wrap(f"[{i}, " + BASE[:2600] + "]-[" + BASE[:2600] + ", 0]" for i in range(n))


def _fam_stacked(n):                    # stacked parameters: the first differs, a long last one
    return _wrap(BASE[:2200] + f"<{i:02d}>-" + BASE[:2200] + "-[tail]-x" for i in range(n))


def _fam_mark_kind(n):                  # the only difference is WHICH mark stands at one place
    return _wrap(BASE[:3000] + MARKS[i] + BASE[3000:] for i in range(n))


def _fam_mark_place(n):                 # the only difference is WHERE one bracket stands
    return _wrap("a" * (300 + 430 * i) + "[" + "a" * (5700 - 430 * i) for i in range(n))


def _fam_segments(n):                   # the same long segments in another order
    import itertools
    segs = [c * 1300 for c in "abcd"]
    perms = list(itertools.permutations(range(4)))
    seps = ["-", "[", "]-[", "::"]
    return _wrap(seps[k % 4].join(segs[j] for j in perms[k]) for k in range(n))


def _fam_long_path(n):                  # the long part is no parameter: class and function names
    return [f"{FILE}::Test" + "C" * 2500 + f"{i:02d}" + "D" * 2500 + "::test_m[p0-x]"
            for i in range(n)]


def _fam_long_file(n):                  # the file's own path differs far in; one shared long id
    return ["tests/" + "d/" * 400 + f"m{i:02d}/" + "e/" * 300 + f"test_t.py::test_kept[{BASE[:3500]}]"
            for i in range(n)]


def _fam_func_far(n):                   # the function differs after a long class name; long shared id
    return [f"{FILE}::Test" + "K" * 900 + f"::test_f{i:02d}[{BASE[:3600]}]" for i in range(n)]


FAMILIES.update({"s_after": _fam_struct_after, "s_before": _fam_struct_before,
                 "s_between": _fam_struct_between, "nested": _fam_nested,
                 "stacked": _fam_stacked, "markkind": _fam_mark_kind,
                 "markplace": _fam_mark_place, "segments": _fam_segments,
                 "longpath": _fam_long_path, "longfile": _fam_long_file,
                 "funcfar": _fam_func_far})


def _short(n):
    return [f"{FUNC}[s{i:02d}]" for i in range(n)]


# ----------------------------------------------------------------- scenarios
# a scenario: (number of tests, its lines given their names, exit code)

def _sc_pass(names):
    return [r for n in names for r in _three(n)]


def _sc_passfail(names):
    return _three(names[0]) + _three(names[1], "failed", **RED)


def _sc_fail_only(names):
    return _three(names[0], "failed", **RED)


def _sc_every_outcome(names):
    a = iter(names)
    recs = []
    recs += _three(next(a))                                              # passed
    recs += _three(next(a), "failed", **RED)                             # failed by assertion
    recs += _three(next(a), "failed", exc_type="ValueError", raised_in="lib/x.py",
                   own_frame=False, raised_by="call")                    # failed otherwise
    n = next(a)                                                          # skipped at setup
    recs += [_line(n, "setup", "skipped"), _line(n, "teardown")]
    n = next(a)                                                          # xfailed
    recs += [_line(n, "setup"), _line(n, "call", "skipped", xfail=True), _line(n, "teardown")]
    recs += _three(next(a), "passed", xfail=True)                        # xpassed
    n = next(a)                                                          # setup error
    recs += [_line(n, "setup", "failed", exc_type="OSError", env=True, raised_by="call",
                   own_frame=False), _line(n, "teardown")]
    n = next(a)                                                          # teardown error
    recs += [_line(n, "setup"), _line(n, "call"),
             _line(n, "teardown", "failed", exc_type="RuntimeError", raised_by="raise",
                   own_frame=True)]
    n = next(a)                                                          # run twice
    recs += [_line(n, "setup"), _line(n, "call", "failed", **RED), _line(n, "teardown"),
             _line(n, "setup"), _line(n, "call"), _line(n, "teardown")]
    n = next(a)                                                          # a failed subtest
    recs += [_line(n, "setup"), _line(n, "call", "failed", sub=True, exc_type="AssertionError"),
             _line(n, "call"), _line(n, "teardown")]
    n = next(a)                                                          # a pass and a skip
    recs += [_line(n, "setup"), _line(n, "call"), _line(n, "call", "skipped"),
             _line(n, "teardown")]
    recs += _three(next(a), probe=True)                                  # probe seen
    recs.append({"kind": "deselected", "n": 3})
    recs.append({"kind": "collect", "nodeid": "tests/test_broken.py", "outcome": "failed",
                 "exc_type": "ImportError", "raised_in": "tests/test_broken.py"})
    recs.append({"kind": "collect", "nodeid": "tests/test_skipped.py", "outcome": "skipped",
                 "exc_type": ""})
    return recs


def _sc_interleaved(names):
    per = [_three(n, "failed" if k % 3 == 1 else "passed",
                  **(RED if k % 3 == 1 else {})) for k, n in enumerate(names)]
    return [per[k][ph] for ph in range(3) for k in range(len(names))]


SCENARIOS = {"pass": (3, _sc_pass, 0), "passfail": (2, _sc_passfail, 1),
             "failonly": (1, _sc_fail_only, 1), "every": (12, _sc_every_outcome, 1),
             "inter": (9, _sc_interleaved, 1)}


@pytest.mark.parametrize("scenario", sorted(SCENARIOS))
@pytest.mark.parametrize("family", sorted(FAMILIES))
def test_long_names_read_as_short_ones_do(family, scenario):
    n, build, code = SCENARIOS[scenario]
    names = FAMILIES[family](n)
    assert len(set(names)) == n
    long_ev = _read(build(names), exit_code=code)
    short_ev = _read(build(_short(n)), exit_code=code)
    assert short_ev.structured and short_ev.why == ""
    assert long_ev.structured, long_ev.why
    assert _shape(long_ev) == _shape(short_ev)


@pytest.mark.parametrize("family", sorted(FAMILIES))
def test_many_long_names_stay_that_many_tests(family):
    n = 12
    names = FAMILIES[family](n)
    recs = [r for k, nm in enumerate(names)
            for r in _three(nm, "failed" if k % 2 else "passed", **(RED if k % 2 else {}))]
    ev = _read(recs, exit_code=1)
    assert ev.structured, ev.why
    assert (ev.passed, ev.failed, ev.failed_assert, ev.executed) == (6, 6, 6, 12)
    assert len(ev.items) == 12 and len(_ids(ev)) == 12
    assert all(isinstance(i.nodeid, str) and i.nodeid for i in ev.items)
    by = _by_outcome(ev)
    assert len(by["passed"]) == 6 and len(by["failed"]) == 6
    assert not by["passed"] & by["failed"]


# ----------------------------------------------------------------- the issue's own shape

def test_issue_scale_run_is_counted_and_passes():
    long_node = f"tests/test_pack.py::test_large_text_is_packed[{ISSUE_TEXT}]"
    assert len(long_node) > 13200
    recs = []
    for i in range(2172 // 3):
        recs += _three(f"tests/test_m{i % 40}.py::test_{i}")
    recs += _three(long_node)                       # its first line is line 2173
    for i in range(1654 - 2172 // 3):
        recs += _three(f"tests/test_z{i % 40}.py::test_{i}")
    ev = _read(recs)
    assert ev.structured and ev.source == "plugin" and ev.why == "", ev.why
    assert (ev.passed, ev.failed, ev.errored, ev.executed) == (1655, 0, 0, 1655)
    assert ev.exact and len(ev.items) == 1655 and len(_ids(ev)) == 1655
    v = E.suite_verdict(ev)
    assert v.key == "suite.passes" and not v.abstained


def test_issue_scale_failing_run_charges_its_test():
    long_node = f"tests/test_pack.py::test_large_text_is_packed[{ISSUE_TEXT}]"
    recs = []
    for i in range(200):
        recs += _three(f"tests/test_m{i % 40}.py::test_{i}")
    recs += _three(long_node, "failed", **RED)
    ev = _read(recs, exit_code=1)
    assert ev.structured, ev.why
    assert (ev.passed, ev.failed, ev.failed_assert) == (200, 1, 1)
    reds = [i for i in ev.items if i.outcome == "failed"]
    assert len(reds) == 1 and reds[0].nodeid and reds[0].exc_type == "AssertionError"
    assert reds[0].raised_in == "src/pack.py"
    v = E.suite_verdict(ev)
    assert v.key == "suite.fails" and v.accuses


@pytest.mark.parametrize("size", [4097, 4098, 4200, 5000, 5850, 8191, 8192, 8193, 10000, 13200,
                                  13300])
def test_one_long_name_of_any_length_keeps_the_run(size):
    node = f"{FUNC}[" + "q" * (size - len(FUNC) - 2) + "]"
    assert len(node) == size
    ev = _read(_three(f"{FILE}::test_short") + _three(node) + _three(f"{FILE}::test_last"))
    assert ev.structured and ev.why == "", ev.why
    assert (ev.passed, ev.failed, ev.executed, len(ev.items)) == (3, 0, 3, 3)
    assert {f"{FILE}::test_short", f"{FILE}::test_last"} < _ids(ev) and len(_ids(ev)) == 3


@pytest.mark.parametrize("form", ["str", "bytes", "utf8", "utf8bytes"])
def test_input_form_does_not_matter(form):
    names = _fam_uni(2)
    ev = _read(_sc_passfail(names), exit_code=1, ascii_=form in ("str", "bytes"),
               as_bytes=form.endswith("bytes"))
    assert ev.structured, ev.why
    assert (ev.passed, ev.failed) == (1, 1) and len(_ids(ev)) == 2


def test_every_input_form_names_the_tests_alike():
    names = _fam_uni(3)
    recs = _sc_pass(names[:2]) + _three(names[2], "failed", **RED)
    got = [_read(recs, exit_code=1, ascii_=a, as_bytes=b)
           for a in (True, False) for b in (True, False)]
    assert all(g.structured for g in got), [g.why for g in got]
    assert all(g == got[0] for g in got)
    assert len(_ids(got[0])) == 3


# ----------------------------------------------------------------- a name is the test's own

def test_the_same_test_has_the_same_name_in_another_run():
    a, b = _fam_end(2)
    both = _read(_three(a) + _three(b, "failed", **RED), exit_code=1)
    only_a = _read(_three(a, "failed", **RED), exit_code=1)
    only_b = _read(_three(b))
    assert both.structured and only_a.structured and only_b.structured
    by = _by_outcome(both)
    assert by["passed"] == _ids(only_a) and by["failed"] == _ids(only_b)
    assert _ids(only_a) != _ids(only_b)


@pytest.mark.parametrize("family", ["mid", "issue", "swap", "length", "s_after", "s_between",
                                    "nested", "markkind", "segments", "longfile"])
def test_names_do_not_depend_on_the_other_tests_of_the_run(family):
    names = FAMILIES[family](5)
    alone = [next(iter(_ids(_read(_three(n))))) for n in names]
    assert len(set(alone)) == 5
    filler = [r for i in range(30) for r in _three(f"tests/test_f.py::test_{i}")]
    rnd = random.Random(7)
    order = list(range(5))
    rnd.shuffle(order)
    recs = list(filler[:45])
    for k in order:
        recs += _three(names[k], "failed" if k == 2 else "passed", **(RED if k == 2 else {}))
    recs += filler[45:]
    ev = _read(recs, exit_code=1)
    assert ev.structured, ev.why
    assert _ids(ev) == set(alone) | {f"tests/test_f.py::test_{i}" for i in range(30)}
    assert _by_outcome(ev)["failed"] == {alone[2]}


def test_order_of_the_reports_does_not_change_the_evidence():
    names = _fam_mid(4) + _fam_end(3) + _short(3)
    per = [_three(n, "failed" if k in (1, 5) else "passed", **(RED if k in (1, 5) else {}))
           for k, n in enumerate(names)]
    straight = [r for p in per for r in p]
    rnd = random.Random(11)
    queue = [list(p) for p in per]
    mixed = []
    while any(queue):
        q = rnd.choice([q for q in queue if q])
        mixed.append(q.pop(0))
    back = [r for p in reversed(per) for r in p]
    evs = [_read(x, exit_code=1) for x in (straight, mixed, back)]
    assert all(e.structured for e in evs), [e.why for e in evs]
    assert (evs[0].passed, evs[0].failed) == (8, 2) and len(_ids(evs[0])) == 10
    assert evs[0] == evs[1] == evs[2]


def test_reading_twice_gives_the_same_evidence():
    recs = _sc_every_outcome(_fam_spread(12))
    one, two = _read(recs, exit_code=1), _read(recs, exit_code=1)
    assert one.structured, one.why
    assert one == two and [i.nodeid for i in one.items] == [i.nodeid for i in two.items]


_CHILD = r"""
import json, sys
from shisai_replay import evidence as E
names = json.loads(sys.stdin.read())
text = ""
for k, n in enumerate(names):
    for when in ("setup", "call", "teardown"):
        text += json.dumps({"kind": "item", "nodeid": n, "when": when,
                            "outcome": "failed" if (k == 1 and when == "call") else "passed"}) + "\n"
text += json.dumps({"kind": "session", "exitstatus": 1}) + "\n"
ev = E.from_pytest_reports(text, exit_code=1)
print(json.dumps([ev.source, ev.passed, ev.failed, [[i.nodeid, i.outcome] for i in ev.items]]))
"""


def test_names_are_the_same_in_another_process():
    names = _fam_mid(3)
    outs = []
    for seed in ("1", "4242"):
        env = dict(os.environ, PYTHONHASHSEED=seed)
        r = subprocess.run([sys.executable, "-c", _CHILD], input=json.dumps(names),
                           capture_output=True, text=True, env=env, timeout=12)
        assert r.returncode == 0, r.stderr[-400:]
        outs.append(json.loads(r.stdout))
    here = _read(_three(names[0]) + _three(names[1], "failed") + _three(names[2]), exit_code=1)
    assert outs[0][:3] == ["plugin", 2, 1]
    assert outs[0] == outs[1]
    assert sorted(map(tuple, outs[0][3])) == sorted((i.nodeid, i.outcome) for i in here.items)


@settings(derandomize=True, database=None, deadline=None, phases=NO_SHRINK, max_examples=40)
@given(length=st.integers(4097, 13000), pos=st.integers(0, 12999),
       ch=st.sampled_from("!Z9 é\\"), fail_first=st.booleans(),
       alphabet=st.sampled_from(["a", "ab", "report with notes. "]))
def test_two_names_one_character_apart_are_two_tests(length, pos, ch, fail_first, alphabet):
    text = (alphabet * (length // len(alphabet) + 1))[:length]
    pos %= length
    other = text[:pos] + ch + text[pos + 1:]
    a, b = f"{FUNC}[{text}]", f"{FUNC}[{other}]"
    recs = (_three(a, "failed", **RED) + _three(b)) if fail_first else \
        (_three(b, "failed", **RED) + _three(a))
    ev = _read(recs, exit_code=1)
    assert ev.structured, ev.why
    assert (ev.passed, ev.failed, len(ev.items), len(_ids(ev))) == (1, 1, 2, 2)
    red = _by_outcome(ev)["failed"]
    assert red == _ids(_read(_three(a if fail_first else b)))


@settings(derandomize=True, database=None, deadline=None, phases=NO_SHRINK, max_examples=25)
@given(data=st.data())
def test_any_set_of_long_names_is_counted_one_by_one(data):
    n = data.draw(st.integers(2, 8))
    texts = data.draw(st.lists(
        st.tuples(st.integers(4100, 9000), st.integers(0, 50), st.sampled_from("abc")),
        min_size=n, max_size=n, unique=True))
    names = [f"{FUNC}[{c * size}{tail}]" for size, tail, c in texts]
    words = [data.draw(st.sampled_from(["passed", "failed"])) for _ in names]
    recs = [r for nm, w in zip(names, words)
            for r in _three(nm, w, **(RED if w == "failed" else {}))]
    code = 1 if "failed" in words else 0
    ev = _read(recs, exit_code=code)
    assert ev.structured, ev.why
    assert (ev.passed, ev.failed) == (words.count("passed"), words.count("failed"))
    assert len(_ids(ev)) == n == len(ev.items)


# ----------------------------------------------------------------- structure in the name

def _pair_is_two_tests(a, b):
    assert a != b
    ev = _read(_three(a, "failed", **RED) + _three(b), exit_code=1)
    assert ev.structured, ev.why
    assert (ev.passed, ev.failed, len(ev.items), len(_ids(ev))) == (1, 1, 2, 2)
    back = _read(_three(b, "failed", **RED) + _three(a), exit_code=1)
    assert _by_outcome(ev)["failed"] == _by_outcome(back)["passed"] == _ids(_read(_three(a)))
    assert _by_outcome(ev)["passed"] == _by_outcome(back)["failed"] == _ids(_read(_three(b)))


@pytest.mark.parametrize("k", range(len(MARKS)), ids=[f"m{k}" for k in range(len(MARKS))])
@pytest.mark.parametrize("side", ["after", "before", "both"])
def test_a_difference_beside_any_mark_is_two_tests(side, k):
    """Two long names that differ at one place, with one kind of mark standing
    (many times) after it, before it, or on both sides."""
    m = MARKS[k]
    run = (m + "w" * 60) * 12
    left = BASE[:2400] + (run if side in ("before", "both") else "")
    right = (run if side in ("after", "both") else "") + BASE[:2400]
    _pair_is_two_tests(f"{FUNC}[{left}ONE{right}]", f"{FUNC}[{left}TWO{right}]")


@pytest.mark.parametrize("where", ["file", "dir", "class", "func", "first", "mid", "last",
                                   "close"])
def test_a_difference_in_any_part_of_a_long_name_is_two_tests(where):
    """file / class / function [ first - mid - last ]: every part long, one differs."""
    def name(x):
        part = {w: "" for w in ("file", "dir", "class", "func", "first", "mid", "last", "close")}
        part[where] = x
        return ("tests/" + "pkg/" * 150 + part["dir"] + "sub/" * 150
                + "test_" + "f" * 300 + part["file"] + "f" * 300 + ".py"
                + "::Test" + "C" * 300 + part["class"] + "C" * 300
                + "::test_" + "u" * 300 + part["func"] + "u" * 300
                + "[" + "p" * 500 + part["first"] + "p" * 500
                + "-" + "q" * 500 + part["mid"] + "q" * 500
                + "-" + "r" * 500 + part["last"] + "r" * 500 + part["close"] + "]")
    _pair_is_two_tests(name("1"), name("2"))


_TOKENS = ["report ", "notes", "caf\\xe9", "[", "]", "::", "/", "-", ".", "...", "(", ")", "#",
           "0", "1", "a", "A", " ", "é", "\\", '"', "_", "test_", ".py", "[x-y]", ","]


@settings(derandomize=True, database=None, deadline=None, phases=NO_SHRINK, max_examples=60)
@given(data=st.data())
def test_any_edit_anywhere_in_a_structured_long_name_is_another_test(data):
    """A long name built of words and marks; one edit (a character changed, put
    in, taken out, or two unlike neighbours swapped) at any place in the WHOLE
    node id makes another test."""
    toks = data.draw(st.lists(st.sampled_from(_TOKENS), min_size=4, max_size=40))
    unit = "".join(toks)
    size = data.draw(st.integers(4200, 9000))
    body = (unit * (size // len(unit) + 1))[:size]
    shape = data.draw(st.sampled_from(["param", "bare", "nested", "path"]))
    a = {"param": f"{FUNC}[{body}]", "bare": f"{FILE}::test_{body}",
         "nested": f"{FUNC}[{body[:size // 2]}]-[{body[size // 2:]}]",
         "path": f"tests/{body[:size // 2]}.py::test_kept[{body[size // 2:]}]"}[shape]
    pos = data.draw(st.integers(0, len(a) - 2))
    kind = data.draw(st.sampled_from(["change", "insert", "delete", "swap"]))
    ch = data.draw(st.sampled_from(["[", "]", ":", "-", "/", ".", "x", "0", " ", "é"]))
    if kind == "change":
        b = a[:pos] + (ch if a[pos] != ch else "~") + a[pos + 1:]
    elif kind == "insert":
        b = a[:pos] + ch + a[pos:]
    elif kind == "delete":
        b = a[:pos] + a[pos + 1:]
    else:
        b = a[:pos] + a[pos + 1] + a[pos] + a[pos + 2:]
    if b == a:                                   # a swap or delete among equal neighbours
        b = a[:pos] + "~" + a[pos + 1:]
    if len(b) <= 4096:
        b = b + "!" * (4097 - len(b))
    _pair_is_two_tests(a, b)


@settings(derandomize=True, database=None, deadline=None, phases=NO_SHRINK, max_examples=30)
@given(data=st.data())
def test_structured_long_names_read_as_short_ones_do(data):
    """Several long structured names that share most of their text, with every
    kind of outcome: the same evidence as the same run with short names."""
    n = 12
    unit = "".join(data.draw(st.lists(st.sampled_from(_TOKENS), min_size=4, max_size=30)))
    size = data.draw(st.integers(4200, 7000))
    body = (unit * (size // len(unit) + 1))[:size]
    places = data.draw(st.lists(st.integers(0, size - 1), min_size=n, max_size=n, unique=True))
    names = [f"{FUNC}[{body[:p]}§{body[p + 1:]}]" for p in places]
    which = data.draw(st.sampled_from(sorted(SCENARIOS)))
    cnt, build, code = SCENARIOS[which]
    long_ev = _read(build(names[:cnt]), exit_code=code)
    assert long_ev.structured, long_ev.why
    assert _shape(long_ev) == _shape(_read(build(_short(cnt)), exit_code=code))


# ----------------------------------------------------------------- a failing one is named

@pytest.mark.parametrize("family", ["end", "mid", "issue", "edge", "uni", "s_after",
                                    "s_between", "nested", "stacked", "markkind", "markplace",
                                    "segments"])
def test_a_narrowed_run_finds_its_long_named_items(family):
    a, b = FAMILIES[family](2)
    red = _read(_three(a) + _three(b, "failed", **RED), exit_code=1)
    green = _read(_three(a) + _three(b))
    assert red.structured and green.structured
    o = E.item_outcome(red, FUNC)
    assert (o.word, o.kind, o.exc_type, o.raised_in) == ("failed", "assertion",
                                                         "AssertionError", "src/pack.py")
    assert E.item_outcome(green, FUNC).word == "passed"
    assert E.item_outcome(red).word == "failed" and E.item_outcome(green).word == "passed"
    other = E.item_outcome(green, f"{FILE}::test_other")
    assert (other.word, other.kind) == ("not run", "not_collected")


def test_a_narrowed_run_tells_two_functions_with_long_ids_apart():
    a = f"{FILE}::test_one[{BASE}]"
    b = f"{FILE}::test_two[{BASE}]"
    ev = _read(_three(a) + _three(b, "failed", **RED), exit_code=1)
    assert ev.structured, ev.why
    assert E.item_outcome(ev, f"{FILE}::test_one").word == "passed"
    assert E.item_outcome(ev, f"{FILE}::test_two").word == "failed"


@pytest.mark.parametrize("family", ["end", "mid", "issue", "length", "s_after", "s_before",
                                    "nested", "stacked", "longpath", "longfile", "funcfar"])
def test_red_tests_of_a_run_name_each_failing_long_test(family):
    from shisai_replay import oracles as OR
    names = FAMILIES[family](4)
    recs = _three(names[0]) + _three(names[1], "failed", **RED) \
        + _three(names[2], "failed", exc_type="ValueError") + _three(names[3])
    ev = _read(recs, exit_code=1)
    assert ev.structured, ev.why
    reds = OR.red_nodes(SimpleNamespace(evidence=ev))
    assert len(reds) == 2 and len(set(reds)) == 2 and all(reds)
    assert set(reds) == _by_outcome(ev)["failed"]
    assert not set(reds) & _by_outcome(ev)["passed"]


def test_a_long_named_test_whose_setup_errored_is_a_red_test():
    from shisai_replay import oracles as OR
    a, b = _fam_mid(2)
    recs = _three(a) + [_line(b, "setup", "failed", exc_type="RuntimeError", own_frame=True,
                              raised_by="raise"), _line(b, "teardown")]
    ev = _read(recs, exit_code=1)
    assert ev.structured, ev.why
    assert (ev.passed, ev.errored) == (1, 1)
    reds = OR.red_nodes(SimpleNamespace(evidence=ev))
    assert len(reds) == 1 and reds[0] in _by_outcome(ev)["error"]
    assert E.item_outcome(ev, FUNC).word == "errored"


@pytest.mark.parametrize("kind", ["assert", "changed"])
def test_suite_verdict_over_a_long_named_failure(kind):
    a, b = _fam_end(2)
    red = RED if kind == "assert" else dict(exc_type="KeyError", raised_in="src/pack.py",
                                            own_frame=True, raised_by="raise")
    ev = _read(_three(a) + _three(b, "failed", **red), exit_code=1)
    v = E.suite_verdict(ev, changed=["src/pack.py"])
    assert v.key == "suite.fails" and v.accuses, v.why
    same = _read(_three(_short(2)[0]) + _three(_short(2)[1], "failed", **red), exit_code=1)
    assert E.suite_verdict(same, changed=["src/pack.py"]) == v


def test_suite_verdict_passes_a_green_run_with_long_names():
    ev = _read(_sc_pass(_fam_issue(3) + _short(2)))
    v = E.suite_verdict(ev)
    assert v.key == "suite.passes", v.why
    assert E.count_verdict(ev, {"passed": 5}) == E.count_verdict(_read(_sc_pass(_short(5))),
                                                                  {"passed": 5})


# ----------------------------------------------------------------- files, tokens, order

def _write(path, recs, token):
    with open(path, "w", encoding="utf-8") as fh:
        for r in recs:
            fh.write(json.dumps(dict(r, token=token) if token else r) + "\n")


def test_a_reports_file_with_long_names_reads(tmp_path):
    out = tmp_path / "reports.jsonl"
    tok = E.evidence_token(out)
    a, b, c = _fam_mid(3)
    recs = _three(f"{FILE}::test_first") + _three(a) + _three(b, "failed", **RED) + _three(c) \
        + [_session(1)]
    _write(out, recs, tok)
    ev = E.from_pytest_reports(out, exit_code=1)
    assert ev.structured, ev.why
    assert (ev.passed, ev.failed, len(_ids(ev))) == (3, 1, 4)
    assert ev == E.from_pytest_reports(out.read_text(), exit_code=1, token=tok)
    assert ev == E.from_pytest_reports(out.read_bytes(), exit_code=1)


def test_another_process_lines_with_long_names_are_set_aside(tmp_path):
    out = tmp_path / "reports.jsonl"
    tok = E.evidence_token(out)
    a, b, c = _fam_end(3)
    own = _three(a) + _three(b)
    with open(out, "w", encoding="utf-8") as fh:
        for r in own:
            fh.write(json.dumps(dict(r, token=tok)) + "\n")
        for r in _three(c, "failed", **RED) + _three(a, "failed", **RED):
            fh.write(json.dumps(dict(r, token="0" * 24)) + "\n")
        fh.write(json.dumps(dict(_session(0), token=tok)) + "\n")
    ev = E.from_pytest_reports(out, exit_code=0)
    assert ev.structured, ev.why
    assert (ev.passed, ev.failed, len(ev.items)) == (2, 0, 2)


@pytest.mark.parametrize("family", ["end", "mid", "issue", "prefix", "s_after", "nested",
                                    "stacked", "longpath", "funcfar"])
def test_reported_order_lists_long_named_tests(tmp_path, family):
    out = tmp_path / "reports.jsonl"
    tok = E.evidence_token(out)
    names = FAMILIES[family](4)
    first, last = f"{FILE}::test_zz_first", f"{FILE}::test_aa_last"
    seq = [first, names[2], names[0], names[3], names[1], last]
    recs = [r for k, n in enumerate(seq)
            for r in _three(n, "failed" if k in (1, 4) else "passed",
                            **(RED if k in (1, 4) else {}))]
    _write(out, recs + [_session(1)], tok)
    ev = E.from_pytest_reports(out, exit_code=1)
    assert ev.structured, ev.why
    order = E.reported_order(out)
    assert len(order) == 6 and len(set(order)) == 6
    assert order[0] == first and order[-1] == last
    assert set(order) == _ids(ev)
    # each place in the order is the test that was reported there
    for k, n in enumerate(seq):
        alone = tmp_path / f"alone{k}.jsonl"
        _write(alone, _three(n) + [_session(0)], E.evidence_token(alone))
        assert E.reported_order(alone) == [order[k]]
    reds = _by_outcome(ev)["failed"]
    assert reds == {order[1], order[4]}


# ----------------------------------------------------------------- the engine's own recorder

_PROJECT_TEST = '''import pytest

TEXT = ("A detailed clinical report with caf\\u00e9 notes. " * 400)[:13200]
PLAIN = ("a detailed clinical report with notes. " * 400)[:13200]


@pytest.mark.parametrize("text", [TEXT, TEXT[:-2] + "!!", PLAIN, PLAIN[:6000] + "?" + PLAIN[6001:],
                                  "short"])
def test_large_text_is_packed(text):
    assert not text.endswith(BAD)


def test_plain():
    assert True
'''


def _record(tmp, bad):
    proj = tmp / "proj"
    (proj / "tests").mkdir(parents=True)
    (proj / "tests" / "test_pack.py").write_text(
        _PROJECT_TEST.replace("BAD", repr(bad)), encoding="utf-8")
    plugin = E.install_plugin(tmp / "evidence")
    reports = plugin.parent / "reports.jsonl"
    env = dict(os.environ)
    for k in list(env):
        if k.startswith(("PYTEST_", "SHISAI_", "COV_")):
            env.pop(k)
    for k, v in E.plugin_env(reports, root=proj).items():
        if v is None:
            env.pop(k, None)
        else:
            env[k] = v
    env["PYTHONPATH"] = str(plugin.parent)
    env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                        *E.pytest_args(), "tests"], cwd=proj, env=env, capture_output=True,
                       text=True, timeout=14)
    return r, reports


@pytest.fixture(scope="module")
def recorded_green(tmp_path_factory):
    return _record(tmp_path_factory.mktemp("green"), "never-there")


@pytest.fixture(scope="module")
def recorded_red(tmp_path_factory):
    return _record(tmp_path_factory.mktemp("red"), "!!")


def test_recorded_green_run_keeps_its_evidence(recorded_green):
    r, reports = recorded_green
    assert r.returncode == 0, r.stdout[-300:]
    ev = E.from_pytest_reports(reports, exit_code=r.returncode)
    assert ev.structured and ev.why == "", ev.why
    assert (ev.passed, ev.failed, ev.errored, ev.executed) == (6, 0, 0, 6)
    assert ev.exact and len(_ids(ev)) == 6


def test_recorded_green_run_passes(recorded_green):
    r, reports = recorded_green
    ev = E.from_pytest_reports(reports, exit_code=r.returncode)
    assert E.suite_verdict(ev).key == "suite.passes"
    assert E.item_outcome(ev, "tests/test_pack.py::test_large_text_is_packed").word == "passed"


def test_recorded_green_run_lists_every_test_in_order(recorded_green):
    r, reports = recorded_green
    ev = E.from_pytest_reports(reports, exit_code=r.returncode)
    order = E.reported_order(reports)
    assert len(order) == 6 and len(set(order)) == 6
    assert set(order) == _ids(ev)
    assert order[-1] == "tests/test_pack.py::test_plain"


def test_recorded_red_run_counts_its_failure(recorded_red):
    r, reports = recorded_red
    assert r.returncode == 1, r.stdout[-300:]
    ev = E.from_pytest_reports(reports, exit_code=r.returncode)
    assert ev.structured and ev.why == "", ev.why
    assert (ev.passed, ev.failed, ev.failed_assert, ev.errored) == (5, 1, 1, 0)
    assert len(_ids(ev)) == 6
    red = [i for i in ev.items if i.outcome == "failed"]
    assert len(red) == 1 and red[0].nodeid and red[0].exc_type == "AssertionError"
    assert red[0].raised_in == "tests/test_pack.py"
    assert red[0].nodeid not in {i.nodeid for i in ev.items if i.outcome == "passed"}


def test_recorded_red_run_fails_and_names_its_test(recorded_red):
    from shisai_replay import oracles as OR
    r, reports = recorded_red
    ev = E.from_pytest_reports(reports, exit_code=r.returncode)
    v = E.suite_verdict(ev)
    assert v.key == "suite.fails" and v.accuses
    o = E.item_outcome(ev, "tests/test_pack.py::test_large_text_is_packed")
    assert (o.word, o.kind) == ("failed", "assertion")
    assert E.item_outcome(ev, "tests/test_pack.py::test_plain").word == "passed"
    reds = OR.red_nodes(SimpleNamespace(evidence=ev))
    assert len(reds) == 1 and reds[0]


def test_recorded_red_run_lists_its_failure_in_its_place(recorded_red):
    from shisai_replay import oracles as OR
    r, reports = recorded_red
    ev = E.from_pytest_reports(reports, exit_code=r.returncode)
    reds = OR.red_nodes(SimpleNamespace(evidence=ev))
    assert len(reds) == 1
    order = E.reported_order(reports)
    assert len(order) == 6 and len(set(order)) == 6
    assert order[-1] == "tests/test_pack.py::test_plain"
    assert order.index(reds[0]) == 1          # the second parameter is the one that fails


# ----------------------------------------------------------------- regressions (hold before the fix)

def test_short_names_are_kept_as_they_are():
    names = [f"{FILE}::test_a", f"{FILE}::test_b[café-1]", f"{FILE}::TestC::test_c[x-y]",
             f"{FUNC}[" + "p" * 200 + "]"]
    ev = _read(_three(names[0]) + _three(names[1], "failed", **RED) + _three(names[2])
               + _three(names[3]), exit_code=1)
    assert ev.structured and ev.exact
    assert [i.nodeid for i in ev.items] == sorted(names)
    assert {i.nodeid: i.outcome for i in ev.items}[names[1]] == "failed"
    assert (ev.passed, ev.failed_assert, ev.failed_other) == (3, 1, 0)


def test_short_run_every_outcome_is_counted_as_before():
    ev = _read(_sc_every_outcome(_short(12)), exit_code=1)
    assert ev.structured and not ev.exact
    assert (ev.passed, ev.failed_assert, ev.failed_other, ev.errored, ev.skipped, ev.xfailed,
            ev.xpassed, ev.deselected) == (4, 3, 1, 3, 2, 1, 1, 3)
    assert ev.collect_errors == (("tests/test_broken.py", "ImportError",
                                  "tests/test_broken.py"),)
    assert sum(1 for i in ev.items if i.outcome == "unranked") == 1


@pytest.mark.parametrize("size", [1000, 4000, 4095, 4096])
def test_a_name_within_the_old_limit_still_counts(size):
    a = f"{FUNC}[" + "q" * (size - len(FUNC) - 2) + "]"
    b = a[:-2] + "!]"
    assert len(a) == size
    ev = _read(_three(a) + _three(b, "failed", **RED), exit_code=1)
    assert ev.structured and (ev.passed, ev.failed) == (1, 1) and len(_ids(ev)) == 2
    assert E.item_outcome(ev, FUNC).word == "failed"


def _bad_lines():
    ok = _three(f"{FILE}::test_ok")
    long_node = f"{FUNC}[{BASE}]"
    return {
        "no_nodeid": [{"kind": "item", "when": "call", "outcome": "passed"}],
        "null_nodeid": [_line(None)],
        "int_nodeid": [_line(12345)],
        "list_nodeid": [_line(["tests/x.py::test_a"])],
        "longlist_nodeid": [_line(["x" * 5000])],
        "dict_nodeid": [_line({"id": "x" * 5000})],
        "bool_nodeid": [_line(True)],
        "bad_when": [_line(f"{FILE}::test_x", "during")],
        "bad_outcome": [_line(f"{FILE}::test_x", "call", "exploded")],
        "no_when": [{"kind": "item", "nodeid": f"{FILE}::test_x", "outcome": "passed"}],
        "long_bad_when": [_line(long_node, "during")],
        "long_bad_outcome": [_line(long_node, "call", "exploded")],
        "long_no_outcome": [{"kind": "item", "nodeid": long_node, "when": "call"}],
        "long_null_when": [_line(long_node, None)],
        "unknown_kind": [{"kind": "mystery", "nodeid": f"{FILE}::test_x"}],
        "long_unknown_kind": [{"kind": "mystery", "nodeid": long_node}],
        "not_object": [["item"]],
    }, ok


@pytest.mark.parametrize("bad", sorted(_bad_lines()[0]))
def test_a_line_that_is_no_report_still_costs_the_run(bad):
    lines, ok = _bad_lines()
    for recs in (ok + lines[bad], lines[bad] + ok, ok + lines[bad] + ok):
        ev = _read(recs)
        assert not ev.structured and ev.source == "absent" and ev.why
        assert ev.passed is None and ev.failed is None and ev.items == ()
        assert E.suite_verdict(ev).abstained


def test_a_line_that_is_not_json_still_costs_the_run():
    text = _text(_three(f"{FILE}::test_ok")) + '{"kind": "item", "nodeid": "' + "x" * 5000 + "\n" \
        + _text([_session(0)])
    ev = E.from_pytest_reports(text, exit_code=0)
    assert not ev.structured and ev.why and ev.passed is None


@pytest.mark.parametrize("case", ["no_session", "two_sessions", "killed", "no_exit", "nothing",
                                  "null_status"])
def test_a_run_that_did_not_finish_is_still_not_counted(case):
    long_node = f"{FUNC}[{BASE}]"
    body = _text(_three(f"{FILE}::test_ok") + _three(long_node))
    end = _text([_session(0)])
    if case == "no_session":
        ev = E.from_pytest_reports(body, exit_code=0)
    elif case == "two_sessions":
        ev = E.from_pytest_reports(body + end + end, exit_code=0)
    elif case == "killed":
        ev = E.from_pytest_reports(body + end, exit_code=0, killed=True)
    elif case == "no_exit":
        ev = E.from_pytest_reports(body + end, exit_code=None)
    elif case == "null_status":
        ev = E.from_pytest_reports(body + _text([{"kind": "session"}]), exit_code=0)
    else:
        ev = E.from_pytest_reports(None, exit_code=0)
    assert ev.passed is None and ev.items == ()
    assert E.suite_verdict(ev).abstained
    assert E.item_outcome(ev, FUNC).word == "not run"


def test_a_failure_beside_exit_zero_still_settles_nothing():
    a, b = _short(2)
    ev = _read(_three(a) + _three(b, "failed", **RED), exit_code=0)
    assert ev.structured and E.suite_verdict(ev).abstained


def test_short_reports_file_reads_with_its_token(tmp_path):
    out = tmp_path / "reports.jsonl"
    tok = E.evidence_token(out)
    a, b, c = _short(3)
    with open(out, "w", encoding="utf-8") as fh:
        for r in _three(b) + _three(a, "failed", **RED):
            fh.write(json.dumps(dict(r, token=tok)) + "\n")
        for r in _three(c, "failed", **RED):
            fh.write(json.dumps(dict(r, token="f" * 24)) + "\n")
        fh.write(json.dumps(dict(_session(1), token=tok)) + "\n")
    ev = E.from_pytest_reports(out, exit_code=1)
    assert ev.structured and (ev.passed, ev.failed) == (1, 1)
    assert [i.nodeid for i in ev.items] == [a, b]
    assert E.reported_order(out) == [b, a]
    assert E.reported_order(tmp_path / "missing.jsonl") == []


def test_record_form_round_trips_for_a_short_run():
    ev = _read(_sc_passfail(_short(2)), exit_code=1)
    d = ev.to_dict()
    assert d["items"] == 2
    back = E.RunEvidence.from_dict(json.loads(json.dumps(d)))
    assert back is not None and (back.passed, back.failed, back.source) == (1, 1, "plugin")


def test_record_form_round_trips_for_a_long_run():
    ev = _read(_sc_passfail(_fam_issue(2)), exit_code=1)
    assert ev.structured, ev.why
    short = _read(_sc_passfail(_short(2)), exit_code=1)
    assert json.loads(json.dumps(ev.to_dict())) == json.loads(json.dumps(short.to_dict()))
    assert E.RunEvidence.from_dict(ev.to_dict()) == E.RunEvidence.from_dict(short.to_dict())
