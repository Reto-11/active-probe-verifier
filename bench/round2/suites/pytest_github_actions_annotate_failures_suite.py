from __future__ import annotations

import re
import urllib.parse

import pytest

pytest_plugins = "pytester"

ERR_SRC = "def test_it():\n    raise ValueError('ratio: 1, 2')\n"
ASSERT_SRC = "def test_it():\n    assert 0\n"
WARN_SRC = (
    "import warnings\n"
    "\n"
    "def test_w():\n"
    "    warnings.warn('careful: a, b')\n"
    "    assert True\n"
)

ANN_RE = re.compile(r"^::(error|warning) file=([^,]*),line=(\d+)::(.*)$")


def enc(path: str) -> str:
    return (
        path.replace("%", "%25")
        .replace("\r", "%0D")
        .replace("\n", "%0A")
        .replace(":", "%3A")
        .replace(",", "%2C")
    )


def write(pytester, rel, src):
    p = pytester.path / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(src, encoding="utf-8")
    return p


def run(pytester, monkeypatch, env=None, args=()):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.delenv("GITHUB_WORKSPACE", raising=False)
    monkeypatch.delenv("PYTEST_RUN_PATH", raising=False)
    for k, v in (env or {}).items():
        if v is None:
            monkeypatch.delenv(k, raising=False)
        else:
            monkeypatch.setenv(k, v)
    return pytester.runpytest_subprocess("-p", "no:cacheprovider", *args)


def annotations(result, kind=None):
    out = []
    for line in result.stderr.lines:
        m = ANN_RE.match(line)
        if m:
            if kind is None or m.group(1) == kind:
                out.append((m.group(1), m.group(2), int(m.group(3)), m.group(4)))
    return out


def raw_ann_lines(result, kind):
    return [ln for ln in result.stderr.lines if ln.startswith(f"::{kind} ")]


# ---------------------------------------------------------------- reported case


def test_issue_example_exact(pytester, monkeypatch):
    write(pytester, "tests/test_sum,fast.py", ERR_SRC)
    result = run(pytester, monkeypatch)
    expected = "::error file=tests/test_sum%2Cfast.py,line=2::test_it%0A%0AValueError: ratio: 1, 2"
    assert expected in result.stderr.lines


def test_colon_and_comma_in_filename(pytester, monkeypatch):
    write(pytester, "test_sum,fast:one.py", ASSERT_SRC)
    result = run(pytester, monkeypatch)
    anns = annotations(result, "error")
    assert len(anns) == 1
    assert anns[0][1] == "test_sum%2Cfast%3Aone.py"
    assert anns[0][2] == 2


@pytest.mark.parametrize(
    "name",
    [
        "test_a,b",
        "test_a:b",
        "test_a%b",
        "test_a,,b",
        "test_a::b",
        "test_,:%",
        "test_lit%2Cx",
        "test_lit%3Ax",
        "test_lit%25x",
        "test_lit%0Ax",
        "test_%",
        "test_%%",
        "test_,",
        "test_:",
    ],
)
def test_error_filename_encoded(pytester, monkeypatch, name):
    write(pytester, name + ".py", ASSERT_SRC)
    result = run(pytester, monkeypatch)
    anns = annotations(result, "error")
    assert len(anns) == 1
    assert anns[0][1] == enc(name + ".py")


def test_literal_percent_sequences_not_double_decoded(pytester, monkeypatch):
    name = "test_%2C%3A%25.py"
    write(pytester, name, ASSERT_SRC)
    result = run(pytester, monkeypatch)
    anns = annotations(result, "error")
    assert len(anns) == 1
    assert anns[0][1] == "test_%252C%253A%2525.py"
    assert urllib.parse.unquote(anns[0][1]) == name


def test_decoding_once_gives_original_path(pytester, monkeypatch):
    rel = "d%2C,:/test_x,:%y.py"
    write(pytester, rel, ASSERT_SRC)
    result = run(pytester, monkeypatch)
    anns = annotations(result, "error")
    assert len(anns) == 1
    assert urllib.parse.unquote(anns[0][1]) == rel


# ---------------------------------------------------------------- directories


@pytest.mark.parametrize(
    "rel",
    [
        "d,1/test_a.py",
        "d:1/test_a.py",
        "d%1/test_a.py",
        "a,b/c:d/test_a.py",
        "d%2C/test_a.py",
        "top/sub,x/deep:y/test_a,b.py",
    ],
)
def test_directory_components_encoded(pytester, monkeypatch, rel):
    write(pytester, rel, ASSERT_SRC)
    result = run(pytester, monkeypatch)
    anns = annotations(result, "error")
    assert len(anns) == 1
    assert anns[0][1] == enc(rel)
    assert "/" in anns[0][1]


def test_separators_around_file_stay_literal(pytester, monkeypatch):
    write(pytester, "a,b/test_c:d.py", ASSERT_SRC)
    result = run(pytester, monkeypatch)
    lines = raw_ann_lines(result, "error")
    assert len(lines) == 1
    assert re.match(r"^::error file=[^,]*,line=\d+::", lines[0])
    assert lines[0].startswith("::error file=a%2Cb/test_c%3Ad.py,line=2::")


# ---------------------------------------------------------------- unchanged


@pytest.mark.parametrize(
    "rel",
    [
        "test_plain.py",
        "sub/test_plain2.py",
        "test_with space.py",
        "test_eq=1.py",
        "test_hash#x.py",
        "test_amp&plus+semi;.py",
        "test_at@x.py",
        "test_é_ü.py",
        "test_a-b.py",
        "test_[x].py",
    ],
)
def test_paths_without_special_chars_unchanged(pytester, monkeypatch, rel):
    write(pytester, rel, ASSERT_SRC)
    result = run(pytester, monkeypatch)
    anns = annotations(result, "error")
    assert len(anns) == 1
    assert anns[0][1] == rel


def test_message_keeps_colon_and_comma_readable(pytester, monkeypatch):
    write(pytester, "test_m.py", ERR_SRC)
    result = run(pytester, monkeypatch)
    expected = "::error file=test_m.py,line=2::test_it%0A%0AValueError: ratio: 1, 2"
    assert expected in result.stderr.lines


def test_message_unaffected_when_filename_special(pytester, monkeypatch):
    write(pytester, "test_m,n:o.py", ERR_SRC)
    result = run(pytester, monkeypatch)
    anns = annotations(result, "error")
    assert len(anns) == 1
    assert anns[0][1] == "test_m%2Cn%3Ao.py"
    assert anns[0][3] == "test_it%0A%0AValueError: ratio: 1, 2"


def test_message_percent_still_encoded_once(pytester, monkeypatch):
    write(
        pytester,
        "test_p,q.py",
        "def test_it():\n    raise ValueError('100% sure, ok: yes')\n",
    )
    result = run(pytester, monkeypatch)
    anns = annotations(result, "error")
    assert len(anns) == 1
    assert anns[0][3] == "test_it%0A%0AValueError: 100%25 sure, ok: yes"


def test_not_enabled_without_github_actions(pytester, monkeypatch):
    write(pytester, "test_off,x.py", ASSERT_SRC)
    result = run(pytester, monkeypatch, env={"GITHUB_ACTIONS": "false"})
    assert not raw_ann_lines(result, "error")
    assert not raw_ann_lines(result, "warning")


def test_passing_tests_emit_no_annotations(pytester, monkeypatch):
    write(pytester, "test_ok,x.py", "def test_ok():\n    assert True\n")
    result = run(pytester, monkeypatch)
    assert not raw_ann_lines(result, "error")


# ---------------------------------------------------------------- warnings


def test_warning_filename_encoded_exact(pytester, monkeypatch):
    write(pytester, "test_w,x:y.py", WARN_SRC)
    result = run(pytester, monkeypatch)
    expected = "::warning file=test_w%2Cx%3Ay.py,line=4::careful: a, b"
    assert expected in result.stderr.lines


@pytest.mark.parametrize(
    "rel",
    [
        "test_w,1.py",
        "test_w:1.py",
        "test_w%1.py",
        "wd,1/test_w.py",
        "wd:1/wd%2/test_w.py",
        "test_w%2C.py",
    ],
)
def test_warning_paths_encoded(pytester, monkeypatch, rel):
    write(pytester, rel, WARN_SRC)
    result = run(pytester, monkeypatch)
    anns = [a for a in annotations(result, "warning") if "careful" in a[3]]
    assert len(anns) == 1
    assert anns[0][1] == enc(rel)
    assert anns[0][2] == 4


def test_warning_plain_path_unchanged(pytester, monkeypatch):
    write(pytester, "sub/test_w_plain.py", WARN_SRC)
    result = run(pytester, monkeypatch)
    anns = [a for a in annotations(result, "warning") if "careful" in a[3]]
    assert len(anns) == 1
    assert anns[0][1] == "sub/test_w_plain.py"


def test_warning_message_unchanged_apart_from_percent_and_newlines(
    pytester, monkeypatch
):
    write(
        pytester,
        "test_wm,x.py",
        "import warnings\n\ndef test_w():\n    warnings.warn('50% done: a, b')\n",
    )
    result = run(pytester, monkeypatch)
    anns = [a for a in annotations(result, "warning") if "done" in a[3]]
    assert len(anns) == 1
    assert anns[0][1] == "test_wm%2Cx.py"
    assert anns[0][3] == "50%25 done: a, b"


def test_exclude_warning_annotations_still_escapes_errors(pytester, monkeypatch):
    write(pytester, "test_e,x.py", WARN_SRC + "\ndef test_f():\n    assert 0\n")
    result = run(pytester, monkeypatch, args=("--exclude-warning-annotations",))
    assert not [a for a in annotations(result, "warning") if "careful" in a[3]]
    errs = annotations(result, "error")
    assert len(errs) == 1
    assert errs[0][1] == "test_e%2Cx.py"


def test_error_and_warning_in_same_file(pytester, monkeypatch):
    write(pytester, "test_b,oth.py", WARN_SRC + "\ndef test_f():\n    assert 0\n")
    result = run(pytester, monkeypatch)
    errs = annotations(result, "error")
    warns = [a for a in annotations(result, "warning") if "careful" in a[3]]
    assert [a[1] for a in errs] == ["test_b%2Coth.py"]
    assert [a[1] for a in warns] == ["test_b%2Coth.py"]


# ---------------------------------------------------------------- PYTEST_RUN_PATH / GITHUB_WORKSPACE


@pytest.mark.parametrize(
    "runpath",
    ["sub,dir", "sub:dir", "sub%dir", "a,b/c:d", "x%2Cy"],
)
def test_relative_run_path_encoded(pytester, monkeypatch, runpath):
    write(pytester, "test_r.py", ASSERT_SRC)
    result = run(pytester, monkeypatch, env={"PYTEST_RUN_PATH": runpath})
    anns = annotations(result, "error")
    assert len(anns) == 1
    assert anns[0][1] == enc(runpath + "/test_r.py")


def test_run_path_with_newline_and_cr(pytester, monkeypatch):
    write(pytester, "test_r.py", ASSERT_SRC)
    runpath = "/nonexistent-zz/a\nb\rc"
    result = run(pytester, monkeypatch, env={"PYTEST_RUN_PATH": runpath})
    anns = annotations(result, "error")
    assert len(anns) == 1
    assert anns[0][1] == "/nonexistent-zz/a%0Ab%0Dc/test_r.py"
    # no raw CR/LF may leak into the command line
    for line in result.stderr.lines:
        assert "\r" not in line


def test_run_path_absolute_special_chars_no_workspace(pytester, monkeypatch):
    write(pytester, "test_r.py", ASSERT_SRC)
    runpath = "/nonexistent-zz/a:b,c%d"
    result = run(pytester, monkeypatch, env={"PYTEST_RUN_PATH": runpath})
    anns = annotations(result, "error")
    assert len(anns) == 1
    assert anns[0][1] == "/nonexistent-zz/a%3Ab%2Cc%25d/test_r.py"


def test_workspace_relative_part_encoded(pytester, monkeypatch):
    write(pytester, "test_r,x.py", ASSERT_SRC)
    result = run(
        pytester,
        monkeypatch,
        env={
            "PYTEST_RUN_PATH": "/nonexistent-zz/wk:one,two/%x",
            "GITHUB_WORKSPACE": "/nonexistent-zz/wk:one,two",
        },
    )
    anns = annotations(result, "error")
    assert len(anns) == 1
    assert anns[0][1] == "%25x/test_r%2Cx.py"


def test_workspace_not_a_parent_keeps_full_path_encoded(pytester, monkeypatch):
    write(pytester, "test_r.py", ASSERT_SRC)
    result = run(
        pytester,
        monkeypatch,
        env={
            "PYTEST_RUN_PATH": "/nonexistent-zz/wk:one,two/%x",
            "GITHUB_WORKSPACE": "/nonexistent-yy/other",
        },
    )
    anns = annotations(result, "error")
    assert len(anns) == 1
    assert anns[0][1] == "/nonexistent-zz/wk%3Aone%2Ctwo/%25x/test_r.py"


def test_workspace_set_to_cwd_with_special_subdirs(pytester, monkeypatch):
    rel = "pk,g:1/test_ws%.py"
    write(pytester, rel, ASSERT_SRC)
    result = run(pytester, monkeypatch, env={"GITHUB_WORKSPACE": str(pytester.path)})
    anns = annotations(result, "error")
    assert len(anns) == 1
    assert anns[0][1] == enc(rel)


def test_workspace_set_plain_paths_unchanged(pytester, monkeypatch):
    write(pytester, "plain/test_ws.py", ASSERT_SRC)
    result = run(pytester, monkeypatch, env={"GITHUB_WORKSPACE": str(pytester.path)})
    anns = annotations(result, "error")
    assert len(anns) == 1
    assert anns[0][1] == "plain/test_ws.py"


def test_warning_with_workspace_and_run_path(pytester, monkeypatch):
    write(pytester, "test_w,z.py", WARN_SRC)
    result = run(
        pytester,
        monkeypatch,
        env={
            "PYTEST_RUN_PATH": "/nonexistent-zz/r:p",
            "GITHUB_WORKSPACE": "/nonexistent-zz",
        },
    )
    anns = [a for a in annotations(result, "warning") if "careful" in a[3]]
    assert len(anns) == 1
    assert anns[0][1] == "r%3Ap/test_w%2Cz.py"


# ---------------------------------------------------------------- larger inputs


def test_many_files_each_annotated_with_own_encoded_path(pytester, monkeypatch):
    names = [
        "test_m1,a.py",
        "test_m2:b.py",
        "test_m3%c.py",
        "test_m4,:%d.py",
        "q,1/test_m5.py",
        "q:2/test_m6.py",
        "q%3/test_m7.py",
        "test_m8_plain.py",
        "test_m9%2Ce.py",
        "r,s/t:u/test_m10%.py",
    ]
    for n in names:
        write(pytester, n, ASSERT_SRC)
    result = run(pytester, monkeypatch)
    got = sorted(a[1] for a in annotations(result, "error"))
    assert got == sorted(enc(n) for n in names)


def test_many_failing_tests_in_one_file(pytester, monkeypatch):
    src = "".join(f"def test_f{i}():\n    assert 0\n\n" for i in range(30))
    write(pytester, "test_many,f:x.py", src)
    result = run(pytester, monkeypatch)
    anns = annotations(result, "error")
    assert len(anns) == 30
    assert {a[1] for a in anns} == {"test_many%2Cf%3Ax.py"}


def test_long_name_with_many_special_chars(pytester, monkeypatch):
    name = "test_" + "x,y:z%" * 15 + ".py"
    write(pytester, name, ASSERT_SRC)
    result = run(pytester, monkeypatch)
    anns = annotations(result, "error")
    assert len(anns) == 1
    assert anns[0][1] == enc(name)
    assert "," not in anns[0][1] and ":" not in anns[0][1]


def test_encoded_value_has_no_raw_reserved_chars(pytester, monkeypatch):
    write(pytester, "a,b/c:d/test_e%f,g:h.py", ASSERT_SRC)
    result = run(pytester, monkeypatch)
    lines = raw_ann_lines(result, "error")
    assert len(lines) == 1
    m = re.match(r"^::error file=(.*?),line=(\d+)::", lines[0])
    assert m
    value = m.group(1)
    assert "," not in value and ":" not in value
    assert value == "a%2Cb/c%3Ad/test_e%25f%2Cg%3Ah.py"
