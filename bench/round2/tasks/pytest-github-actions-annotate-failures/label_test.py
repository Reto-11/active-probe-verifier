from __future__ import annotations

import os
import subprocess
import sys

import pytest

REMOVED_ENV = {
    "GITHUB_WORKSPACE",
    "PYTEST_RUN_PATH",
    "PYTEST_ADDOPTS",
    "PYTEST_DISABLE_PLUGIN_AUTOLOAD",
    "PYTEST_PLUGINS",
    "PYTHONWARNINGS",
}


def error_source(message="boom"):
    return f"def test_it():\n    raise ValueError({message!r})\n"


def warning_source(message="careful"):
    return (
        "import warnings\n\ndef test_it():\n"
        f"    warnings.warn({message!r}, UserWarning)\n"
    )


def run(project, relpath, source, *args, **extra_env):
    """Run pytest on one file and return the lines written to stderr."""
    target = project / relpath
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(source, encoding="utf-8")
    (project / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k not in REMOVED_ENV}
    env.update(
        GITHUB_ACTIONS="true", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1"
    )
    env.update(extra_env)
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", *args],
        cwd=str(project),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=15,
        check=False,
    )
    return proc.stderr.decode("utf-8").split("\n")


def assert_error(lines, path):
    expected = f"::error file={path},line=2::test_it%0A%0AValueError: boom"
    assert lines.count(expected) == 1, lines


def assert_warning(lines, path):
    expected = f"::warning file={path},line=4::careful"
    assert lines.count(expected) == 1, lines


@pytest.mark.parametrize(
    ("relpath", "expected"),
    [
        pytest.param("test_100%.py", "test_100%25.py", id="percent"),
        pytest.param("test_a\rb.py", "test_a%0Db.py", id="cr"),
        pytest.param("test_a\nb.py", "test_a%0Ab.py", id="lf"),
        pytest.param("test_a:b.py", "test_a%3Ab.py", id="colon"),
        pytest.param("test_a,b.py", "test_a%2Cb.py", id="comma"),
        pytest.param(
            "test_a,b,c:d:e%f%g.py",
            "test_a%2Cb%2Cc%3Ad%3Ae%25f%25g.py",
            id="repeated",
        ),
        pytest.param(
            "test_%:,\r\nx.py", "test_%25%3A%2C%0D%0Ax.py", id="all_adjacent"
        ),
        pytest.param(
            "test_a%2Cb%3Ac%0Ad%25.py",
            "test_a%252Cb%253Ac%250Ad%2525.py",
            id="looks_encoded",
        ),
        pytest.param(
            "a,b/50%/c:d/test_x.py", "a%2Cb/50%25/c%3Ad/test_x.py", id="directories"
        ),
    ],
)
def test_s1_error_path_is_encoded(tmp_path, relpath, expected):
    assert_error(run(tmp_path, relpath, error_source()), expected)


@pytest.mark.parametrize(
    ("relpath", "expected"),
    [
        pytest.param("test_a,b:c.py", "test_a%2Cb%3Ac.py", id="comma_colon"),
        pytest.param("test_a\r\nb.py", "test_a%0D%0Ab.py", id="crlf"),
        pytest.param("test_9%_%2C.py", "test_9%25_%252C.py", id="percent"),
        pytest.param("x,y/z:1/test_x.py", "x%2Cy/z%3A1/test_x.py", id="directories"),
    ],
)
def test_s2_warning_path_is_encoded(tmp_path, relpath, expected):
    assert_warning(run(tmp_path, relpath, warning_source()), expected)


def test_s3_error_path_relative_to_workspace(tmp_path):
    workspace = tmp_path / "repo"
    project = workspace / "sub,dir:1%"
    project.mkdir(parents=True)
    lines = run(
        project, "test_x.py", error_source(), GITHUB_WORKSPACE=str(workspace)
    )
    assert_error(lines, "sub%2Cdir%3A1%25/test_x.py")


def test_s3_warning_path_relative_to_workspace(tmp_path):
    workspace = tmp_path / "repo"
    project = workspace / "sub,dir:1%"
    project.mkdir(parents=True)
    lines = run(
        project, "test_x.py", warning_source(), GITHUB_WORKSPACE=str(workspace)
    )
    assert_warning(lines, "sub%2Cdir%3A1%25/test_x.py")


def test_s3_path_outside_workspace(tmp_path):
    project = tmp_path / "repo"
    project.mkdir()
    lines = run(
        project,
        "test_a,b.py",
        error_source(),
        GITHUB_WORKSPACE=str(tmp_path / "elsewhere"),
    )
    assert_error(lines, "test_a%2Cb.py")


def test_s3_error_relative_run_path(tmp_path):
    lines = run(
        tmp_path, "test_a,b.py", error_source(), PYTEST_RUN_PATH="pkg:one,50%"
    )
    assert_error(lines, "pkg%3Aone%2C50%25/test_a%2Cb.py")


def test_s3_warning_absolute_run_path(tmp_path):
    lines = run(
        tmp_path, "test_x.py", warning_source(), PYTEST_RUN_PATH="/ci,1/build:2"
    )
    assert_warning(lines, "/ci%2C1/build%3A2/test_x.py")


def test_s3_native_traceback(tmp_path):
    lines = run(tmp_path, "test_a,b:c%.py", error_source(), "--tb=native")
    prefix = "::error file=test_a%2Cb%3Ac%25.py,line="
    assert sum(line.startswith(prefix) for line in lines) == 1, lines


def test_s3_strict_xfail(tmp_path):
    source = (
        "import pytest\n\n"
        "@pytest.mark.xfail(strict=True)\n"
        "def test_it():\n    pass\n"
    )
    lines = run(tmp_path, "test_a,b:c%.py", source)
    prefix = "::error file=test_a%2Cb%3Ac%25.py,line="
    assert sum(line.startswith(prefix) for line in lines) == 1, lines


@pytest.mark.parametrize(
    ("relpath", "expected_path"),
    [
        pytest.param("test_x.py", "test_x.py", id="plain_path"),
        pytest.param("test_x,y.py", "test_x%2Cy.py", id="special_path"),
    ],
)
def test_s4_error_message_encoding(tmp_path, relpath, expected_path):
    lines = run(tmp_path, relpath, error_source("a: 50%, b::c\nd\re"))
    expected = (
        f"::error file={expected_path},line=2::"
        "test_it%0A%0AValueError: a: 50%25, b::c%0Ad%0De"
    )
    assert lines.count(expected) == 1, lines


def test_s4_warning_message_encoding(tmp_path):
    lines = run(tmp_path, "test_x,y.py", warning_source("a: 50%, b::c\nd\re"))
    expected = "::warning file=test_x%2Cy.py,line=4::a: 50%25, b::c%0Ad%0De"
    assert lines.count(expected) == 1, lines


def test_s4_test_id_in_message_stays_readable(tmp_path):
    source = (
        "import pytest\n\n"
        "@pytest.mark.parametrize('v', ['a:b,c'])\n"
        "def test_it(v):\n"
        "    raise ValueError('boom')\n"
    )
    lines = run(tmp_path, "test_x,y.py", source)
    expected = (
        "::error file=test_x%2Cy.py,line=5::test_it[a:b,c]%0A%0AValueError: boom"
    )
    assert lines.count(expected) == 1, lines


@pytest.mark.parametrize(
    "relpath",
    [
        pytest.param("tests/unit/test_plain-name_1.py", id="plain"),
        pytest.param("my tests/test_a (1) [x]=;&+#@!.py", id="punctuation"),
        pytest.param("test_caf\u00e9_\u65e5\u672c.py", id="non_ascii"),
    ],
)
def test_s5_other_error_paths_unchanged(tmp_path, relpath):
    assert_error(run(tmp_path, relpath, error_source()), relpath)


def test_s5_other_warning_path_unchanged(tmp_path):
    relpath = "my tests/test_caf\u00e9 [x]=;&.py"
    assert_warning(run(tmp_path, relpath, warning_source()), relpath)


def test_s5_other_characters_next_to_encoded_ones(tmp_path):
    lines = run(tmp_path, "my dir/test_\u00e9 =,;[x].py", error_source())
    assert_error(lines, "my dir/test_\u00e9 =%2C;[x].py")
