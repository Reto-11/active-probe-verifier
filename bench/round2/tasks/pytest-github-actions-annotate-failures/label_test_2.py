from __future__ import annotations

import os
import re

pytest_plugins = "pytester"

CR = chr(13)
LF = chr(10)

_TABLE = {"%25": "%", "%0D": CR, "%0A": LF, "%3A": ":", "%2C": ","}


def enc(value):
    return (
        value.replace("%", "%25")
        .replace(CR, "%0D")
        .replace(LF, "%0A")
        .replace(":", "%3A")
        .replace(",", "%2C")
    )


def dec(value):
    return re.sub("%(25|0D|0A|3A|2C)", lambda m: _TABLE[m.group(0)], value)


def src(*lines):
    return LF.join(lines) + LF


FAIL_L2 = src("def test_it():", "    assert 0")

WARN_L5 = src(
    "import warnings",
    "",
    "",
    "def test_it():",
    '    warnings.warn("careful: a, b", UserWarning)',
)

EW_L5_L6 = src(
    "import warnings",
    "",
    "",
    "def test_it():",
    '    warnings.warn("w", UserWarning)',
    "    assert 0",
)


def write(pytester, parts, text):
    path = pytester.path.joinpath(*parts)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def run(pytester, monkeypatch, *args, workspace=None, runpath=None):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("PYTHONIOENCODING", "utf-8")
    for name, value in (("GITHUB_WORKSPACE", workspace), ("PYTEST_RUN_PATH", runpath)):
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)
    result = pytester.runpytest_subprocess("-p", "no:cacheprovider", *args)
    return result.stderr.lines


def annotations(lines, kind):
    return [line for line in lines if line.startswith("::" + kind + " ")]


def assert_prefix(lines, prefix):
    assert any(line.startswith(prefix) for line in lines), (prefix, lines)


# ---------------------------------------------------------------- S1


def test_s1_issue_example_exact_line(pytester, monkeypatch):
    write(
        pytester,
        ["tests", "test_sum,fast.py"],
        src("def test_it():", '    raise ValueError("ratio: 1, 2")'),
    )
    lines = run(pytester, monkeypatch)
    expected = (
        "::error file=tests/test_sum%2Cfast.py,line=2::"
        "test_it%0A%0AValueError: ratio: 1, 2"
    )
    assert expected in lines, lines


def test_s1_colon_and_comma_in_directory_names(pytester, monkeypatch):
    write(pytester, ["a:b,c", "d,e", "test_dirs.py"], FAIL_L2)
    lines = run(pytester, monkeypatch)
    assert_prefix(lines, "::error file=a%3Ab%2Cc/d%2Ce/test_dirs.py,line=2::")


def test_s1_literal_percent_sequences_round_trip(pytester, monkeypatch):
    name = "test_p%2C%25%3A%.py"
    write(pytester, [name], FAIL_L2)
    lines = run(pytester, monkeypatch)
    assert_prefix(lines, "::error file=test_p%252C%2525%253A%25.py,line=2::")
    errors = annotations(lines, "error")
    assert len(errors) == 1, lines
    value = errors[0][len("::error file="):].split(",line=")[0]
    assert dec(value) == name


def test_s1_repeated_adjacent_characters(pytester, monkeypatch):
    write(pytester, ["test_r,,::%%.py"], FAIL_L2)
    lines = run(pytester, monkeypatch)
    assert_prefix(lines, "::error file=test_r%2C%2C%3A%3A%25%25.py,line=2::")


def test_s1_characters_at_component_edges(pytester, monkeypatch):
    write(pytester, [",lead:", "%mid%", "test_end,.py"], FAIL_L2)
    lines = run(pytester, monkeypatch)
    assert_prefix(
        lines, "::error file=%2Clead%3A/%25mid%25/test_end%2C.py,line=2::"
    )


def test_s1_carriage_return_and_line_feed(pytester, monkeypatch):
    write(pytester, ["lf" + LF + "d", "test_lf.py"], FAIL_L2)
    write(pytester, ["cr" + CR + "d", "test_cr.py"], FAIL_L2)
    write(pytester, ["both" + CR + LF + ",%", "test_both.py"], FAIL_L2)
    lines = run(pytester, monkeypatch)
    assert_prefix(lines, "::error file=lf%0Ad/test_lf.py,line=2::")
    assert_prefix(lines, "::error file=cr%0Dd/test_cr.py,line=2::")
    assert_prefix(lines, "::error file=both%0D%0A%2C%25/test_both.py,line=2::")


def test_s1_every_failure_encoded_once(pytester, monkeypatch):
    write(
        pytester,
        ["x,y:z", "test_multi%.py"],
        src(
            "def test_one():",
            "    assert 0",
            "",
            "",
            "def test_two():",
            "    assert 1 == 2",
            "",
            "",
            "def test_ok():",
            "    pass",
        ),
    )
    lines = run(pytester, monkeypatch)
    errors = annotations(lines, "error")
    assert len(errors) == 2, lines
    prefix = "::error file=x%2Cy%3Az/test_multi%25.py,line="
    assert_prefix(errors, prefix + "2::")
    assert_prefix(errors, prefix + "6::")


# ---------------------------------------------------------------- S2


def test_s2_warning_file_encoded(pytester, monkeypatch):
    write(pytester, ["test_w,a:b.py"], WARN_L5)
    lines = run(pytester, monkeypatch)
    expected = "::warning file=test_w%2Ca%3Ab.py,line=5::careful: a, b"
    assert expected in lines, lines


def test_s2_warning_cr_lf_percent_directory(pytester, monkeypatch):
    write(pytester, ["w%25" + CR + LF + "d", "test_wd.py"], WARN_L5)
    lines = run(pytester, monkeypatch)
    expected = "::warning file=w%2525%0D%0Ad/test_wd.py,line=5::careful: a, b"
    assert expected in lines, lines


def test_s2_error_and_warning_share_encoding(pytester, monkeypatch):
    write(pytester, ["e,w:dir", "test_ew%.py"], EW_L5_L6)
    lines = run(pytester, monkeypatch)
    value = "e%2Cw%3Adir/test_ew%25.py"
    assert "::warning file=" + value + ",line=5::w" in lines, lines
    assert_prefix(lines, "::error file=" + value + ",line=6::")


def test_s2_warning_from_helper_module(pytester, monkeypatch):
    write(
        pytester,
        ["h:,d", "helperw.py"],
        src(
            "import warnings",
            "",
            "",
            "def emit():",
            '    warnings.warn("from helper", UserWarning)',
        ),
    )
    write(
        pytester,
        ["h:,d", "test_hw.py"],
        src("import helperw", "", "", "def test_it():", "    helperw.emit()"),
    )
    lines = run(pytester, monkeypatch)
    expected = "::warning file=h%3A%2Cd/helperw.py,line=5::from helper"
    assert expected in lines, lines


# ---------------------------------------------------------------- S3


def test_s3_run_path_encoded(pytester, monkeypatch):
    write(pytester, ["test_rp.py"], FAIL_L2)
    lines = run(pytester, monkeypatch, runpath="sub,dir:1%/x")
    assert_prefix(lines, "::error file=sub%2Cdir%3A1%25/x/test_rp.py,line=2::")


def test_s3_run_path_inside_workspace(pytester, monkeypatch):
    write(pytester, ["test_rw.py"], FAIL_L2)
    lines = run(pytester, monkeypatch, workspace=os.getcwd(), runpath="r:1,%2C")
    assert_prefix(lines, "::error file=r%3A1%2C%252C/test_rw.py,line=2::")


def test_s3_workspace_parent_adds_directory(pytester, monkeypatch):
    cwd = os.getcwd()
    write(pytester, ["test_wp.py"], FAIL_L2)
    runpath = "q," + LF + "z"
    lines = run(
        pytester, monkeypatch, workspace=os.path.dirname(cwd), runpath=runpath
    )
    original = os.path.basename(cwd) + "/" + runpath + "/test_wp.py"
    assert_prefix(lines, "::error file=" + enc(original) + ",line=2::")


def test_s3_workspace_outside_keeps_reported_path(pytester, monkeypatch):
    write(pytester, ["o,ut:d", "test_out.py"], FAIL_L2)
    lines = run(pytester, monkeypatch, workspace="/nonexistent,ws:dir/deeper")
    assert_prefix(lines, "::error file=o%2Cut%3Ad/test_out.py,line=2::")


def test_s3_workspace_with_special_file(pytester, monkeypatch):
    write(pytester, ["d,1", "test_wsf:2.py"], FAIL_L2)
    lines = run(pytester, monkeypatch, workspace=os.getcwd())
    assert_prefix(lines, "::error file=d%2C1/test_wsf%3A2.py,line=2::")


def test_s3_warning_with_run_path_and_workspace(pytester, monkeypatch):
    write(pytester, ["test_wr.py"], WARN_L5)
    lines = run(pytester, monkeypatch, workspace=os.getcwd(), runpath="wr,:%")
    expected = "::warning file=wr%2C%3A%25/test_wr.py,line=5::careful: a, b"
    assert expected in lines, lines


def test_s3_strict_xpass_failure(pytester, monkeypatch):
    write(
        pytester,
        ["test_x,p:s.py"],
        src(
            "import pytest",
            "pytestmark = pytest.mark.xfail(strict=True)",
            "",
            "",
            "def test_it():",
            "    pass",
        ),
    )
    lines = run(pytester, monkeypatch)
    assert_prefix(lines, "::error file=test_x%2Cp%3As.py,line=5::")


def test_s3_native_traceback_failure(pytester, monkeypatch):
    write(
        pytester,
        ["n:a,t", "test_native.py"],
        src(
            "def helper():",
            "    return 1",
            "",
            "",
            "def test_it():",
            "    assert helper() == 2",
        ),
    )
    lines = run(pytester, monkeypatch, "--tb=native")
    assert_prefix(lines, "::error file=n%3Aa%2Ct/test_native.py,line=5::")


def test_s3_failure_in_helper_reports_test_file(pytester, monkeypatch):
    write(
        pytester,
        ["c:a,ll", "helperc.py"],
        src("def boom():", '    raise ValueError("deep")'),
    )
    write(
        pytester,
        ["c:a,ll", "test_caller.py"],
        src("import helperc", "", "", "def test_it():", "    helperc.boom()"),
    )
    lines = run(pytester, monkeypatch)
    assert_prefix(lines, "::error file=c%3Aa%2Cll/test_caller.py,line=5::")
    errors = annotations(lines, "error")
    assert len(errors) == 1, lines


# ---------------------------------------------------------------- S4


def test_s4_error_message_encoding_kept(pytester, monkeypatch):
    write(
        pytester,
        ["test_m,s:g.py"],
        src("def test_it():", '    raise ValueError("50%: a,b c:d")'),
    )
    lines = run(pytester, monkeypatch)
    expected = (
        "::error file=test_m%2Cs%3Ag.py,line=2::"
        "test_it%0A%0AValueError: 50%25: a,b c:d"
    )
    assert expected in lines, lines


def test_s4_warning_message_encoding_kept(pytester, monkeypatch):
    write(
        pytester,
        ["te,st:dir", "test_wm.py"],
        src(
            "import warnings",
            "",
            "",
            "def test_it():",
            '    warnings.warn("50%: x, y" + chr(10) + "next:z", UserWarning)',
        ),
    )
    lines = run(pytester, monkeypatch)
    expected = "::warning file=te%2Cst%3Adir/test_wm.py,line=5::50%25: x, y%0Anext:z"
    assert expected in lines, lines


# ---------------------------------------------------------------- S5


def test_s5_plain_paths_unchanged(pytester, monkeypatch):
    write(pytester, ["tests", "test_plain.py"], FAIL_L2)
    write(pytester, ["test_plain_warn.py"], WARN_L5)
    lines = run(pytester, monkeypatch)
    assert_prefix(lines, "::error file=tests/test_plain.py,line=2::test_it")
    assert "::warning file=test_plain_warn.py,line=5::careful: a, b" in lines, lines


def test_s5_plain_run_path_and_workspace_unchanged(pytester, monkeypatch):
    write(pytester, ["test_pw.py"], FAIL_L2)
    lines = run(pytester, monkeypatch, workspace=os.getcwd(), runpath="pl/ain")
    assert_prefix(lines, "::error file=pl/ain/test_pw.py,line=2::")


def test_s5_other_characters_unchanged(pytester, monkeypatch):
    directory = "sp ace=eq;semi#&+~\u00e9'"
    write(pytester, [directory, "test_o-th@er.py"], EW_L5_L6)
    lines = run(pytester, monkeypatch)
    value = directory + "/test_o-th@er.py"
    assert "::warning file=" + value + ",line=5::w" in lines, lines
    assert_prefix(lines, "::error file=" + value + ",line=6::")


def test_s5_command_punctuation_stays_literal(pytester, monkeypatch):
    write(pytester, ["p,q", "test_pa:1.py"], EW_L5_L6)
    write(pytester, ["r:s%", "test_pb,2.py"], FAIL_L2)
    lines = run(pytester, monkeypatch)
    pattern = re.compile("::(error|warning) file=([^,:]*),line=([0-9]+)::")
    found = set()
    for line in annotations(lines, "error") + annotations(lines, "warning"):
        match = pattern.match(line)
        assert match is not None, line
        found.add((match.group(1), dec(match.group(2)), int(match.group(3))))
    assert ("warning", "p,q/test_pa:1.py", 5) in found, lines
    assert ("error", "p,q/test_pa:1.py", 6) in found, lines
    assert ("error", "r:s%/test_pb,2.py", 2) in found, lines
