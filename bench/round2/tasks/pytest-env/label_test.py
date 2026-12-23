from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Callable, NamedTuple
from unittest import mock

import pytest

import pytest_env.plugin  # noqa: F401  # imported here so the inner runs find it after changing directory

pytest_plugins = ["pytester"]

DUMP_TEST = """
import json
import os
from pathlib import Path


def test_dump():
    Path(os.environ["DUMP_FILE"]).write_text(json.dumps(dict(os.environ)), encoding="utf-8")
"""

USAGE_ERROR = 4


class Outcome(NamedTuple):
    code: int
    stdout: str
    stderr: str
    values: dict[str, str] | None


Runner = Callable[..., Outcome]


def template(name: str, value: str, *, skip: bool = False) -> str:
    suffix = ", skip_if_set = true" if skip else ""
    return name + ' = { value = "' + value + '", transform = true' + suffix + " }\n"


@pytest.fixture
def run(tmp_path: Path, pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch) -> Runner:
    def _run(
        root: str,
        nested: str = "",
        *,
        shell: dict[str, str] | None = None,
        files: dict[str, str] | None = None,
        args: tuple[str, ...] = (),
        merge: bool = True,
    ) -> Outcome:
        project = tmp_path / "project"
        package = project / "packages" / "app"
        package.mkdir(parents=True)
        (project / "pyproject.toml").write_text(
            '[tool.pytest.ini_options]\npython_files = ["test_*.py"]\n[tool.pytest_env]\n'
            + ("merge_nested = true\n" if merge else "")
            + root,
            encoding="utf-8",
        )
        if nested:
            (package / "pyproject.toml").write_text("[tool.pytest_env]\n" + nested, encoding="utf-8")
        for name, text in (files or {}).items():
            (project / name).write_text(text, encoding="utf-8")
        (package / "test_dump.py").write_text(DUMP_TEST, encoding="utf-8")
        dump = tmp_path / "dump.json"
        env: dict[str, Any] = {
            key: value
            for key, value in os.environ.items()
            if key not in {"PYTEST_ADDOPTS", "PYTEST_PLUGINS"} and not key.startswith("PE_")
        }
        env.update(shell or {})
        env["DUMP_FILE"] = str(dump)
        # The plugin is loaded by name, so the runs do not depend on its entry point being installed.
        env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
        monkeypatch.chdir(project)
        with mock.patch.dict(os.environ, env, clear=True):
            result = pytester.runpytest_inprocess(
                "-p", "pytest_env.plugin", "-p", "no:cacheprovider", *args, "packages/app"
            )
        values = json.loads(dump.read_text(encoding="utf-8")) if dump.exists() else None
        return Outcome(int(result.ret), result.stdout.str(), result.stderr.str(), values)

    return _run


def assert_values(outcome: Outcome, expected: dict[str, str]) -> None:
    assert outcome.code == 0, outcome.stdout + outcome.stderr
    assert outcome.values is not None
    assert {key: outcome.values.get(key) for key in expected} == expected


def assert_usage_error(outcome: Outcome) -> None:
    assert outcome.code == USAGE_ERROR, outcome.stdout + outcome.stderr
    assert outcome.values is None


SKIPPED = template("PE_MODE", "{PE_STORE}", skip=True)
DEPENDENT = template("PE_STORE", "{PE_MODE}")


@pytest.mark.parametrize(
    ("root_extra", "nested_extra", "shell", "files", "args", "value"),
    [
        pytest.param("", "", {"PE_MODE": "shell"}, {}, (), "shell", id="shell"),
        pytest.param("", "", {"PE_MODE": ""}, {}, (), "", id="shell-empty"),
        pytest.param('env_files = ["root.env"]\n', "", {}, {"root.env": "PE_MODE=file\n"}, (), "file", id="root-env-file"),
        pytest.param('env_files = ["root.env"]\n', "", {}, {"root.env": "PE_MODE=\n"}, (), "", id="env-file-empty"),
        pytest.param(
            "",
            'env_files = ["app.env"]\n',
            {},
            {"packages/app/app.env": "PE_MODE=nested\n"},
            (),
            "nested",
            id="nested-env-file",
        ),
        pytest.param("", "", {}, {"cli.env": "PE_MODE=cli\n"}, ("--envfile=cli.env",), "cli", id="cli-env-file"),
        pytest.param(
            'env_files = ["root.env"]\n',
            "",
            {},
            {"root.env": "PE_OTHER=x\n", "cli.env": "PE_MODE=extended\n"},
            ("--envfile=+cli.env",),
            "extended",
            id="cli-env-file-extends",
        ),
    ],
)
def test_s1_already_set_template_is_ignored(
    run: Runner,
    root_extra: str,
    nested_extra: str,
    shell: dict[str, str],
    files: dict[str, str],
    args: tuple[str, ...],
    value: str,
) -> None:
    outcome = run(SKIPPED + root_extra, DEPENDENT + nested_extra, shell=shell, files=files, args=args)
    assert_values(outcome, {"PE_MODE": value, "PE_STORE": value})


@pytest.mark.parametrize(
    ("root", "nested", "shell", "expected"),
    [
        pytest.param(
            SKIPPED + DEPENDENT, "", {"PE_MODE": "shell"}, {"PE_MODE": "shell", "PE_STORE": "shell"}, id="same-table"
        ),
        pytest.param(
            DEPENDENT, SKIPPED, {"PE_MODE": "shell"}, {"PE_MODE": "shell", "PE_STORE": "shell"}, id="skipped-in-nested"
        ),
        pytest.param(
            template("PE_FIRST", "{PE_SECOND}-1") + template("PE_SECOND", "{PE_MODE}-2"),
            template("PE_MODE", "{PE_FIRST}", skip=True),
            {"PE_MODE": "shell"},
            {"PE_MODE": "shell", "PE_SECOND": "shell-2", "PE_FIRST": "shell-2-1"},
            id="long-chain-needs-reordering",
        ),
        pytest.param(
            template("PE_USER", "{PE_MODE}+{PE_OTHER}") + template("PE_MODE", "{PE_OTHER}", skip=True),
            template("PE_OTHER", "{PE_MODE}{PE_USER}", skip=True),
            {"PE_MODE": "m", "PE_OTHER": "o"},
            {"PE_MODE": "m", "PE_OTHER": "o", "PE_USER": "m+o"},
            id="two-skipped",
        ),
        pytest.param(
            template("PE_MODE", "{PE_OTHER}", skip=True),
            template("PE_OTHER", "{PE_MODE}-o", skip=True),
            {"PE_MODE": "shell"},
            {"PE_MODE": "shell", "PE_OTHER": "shell-o"},
            id="only-one-of-two-is-set",
        ),
    ],
)
def test_s2_any_table_and_any_number_of_entries(
    run: Runner, root: str, nested: str, shell: dict[str, str], expected: dict[str, str]
) -> None:
    assert_values(run(root, nested, shell=shell), expected)


def test_s2_three_tables_with_env_file_in_the_middle(run: Runner) -> None:
    middle = "[tool.pytest_env]\n" + 'env_files = ["middle.env"]\n' + template("PE_SECOND", "{PE_MODE}-2")
    outcome = run(
        template("PE_FIRST", "{PE_SECOND}-1"),
        template("PE_MODE", "{PE_FIRST}", skip=True),
        files={"packages/pyproject.toml": middle, "packages/middle.env": "PE_MODE=file\n"},
    )
    assert_values(outcome, {"PE_MODE": "file", "PE_SECOND": "file-2", "PE_FIRST": "file-2-1"})


def test_s3_unset_conditional_template_follows_its_references(run: Runner) -> None:
    outcome = run(
        template("PE_MODE", "{PE_BASE}-d", skip=True),
        template("PE_BASE", "{PE_LEAF}-b") + 'PE_LEAF = "x"\n',
    )
    assert_values(outcome, {"PE_LEAF": "x", "PE_BASE": "x-b", "PE_MODE": "x-b-d"})


def test_s3_unset_conditional_template_in_a_cycle_is_an_error(run: Runner) -> None:
    assert_usage_error(run(SKIPPED, DEPENDENT))


def test_s3_real_cycle_beside_a_skipped_entry_is_an_error(run: Runner) -> None:
    outcome = run(
        template("PE_MODE", "{PE_A}", skip=True) + template("PE_A", "{PE_B}"),
        template("PE_B", "{PE_A}"),
        shell={"PE_MODE": "shell"},
    )
    assert_usage_error(outcome)


def test_s4_overwriting_template_sees_final_value(run: Runner) -> None:
    outcome = run(
        template("PE_VALUE", "{PE_BASE}"),
        'PE_BASE = "new"\n',
        shell={"PE_VALUE": "old", "PE_BASE": "stale"},
    )
    assert_values(outcome, {"PE_VALUE": "new", "PE_BASE": "new"})


@pytest.mark.parametrize("source", ["shell", "env-file"])
def test_s4_cycle_of_overwriting_templates_is_an_error(run: Runner, source: str) -> None:
    root = template("PE_A", "{PE_B}")
    nested = template("PE_B", "{PE_A}")
    if source == "shell":
        outcome = run(root, nested, shell={"PE_A": "a", "PE_B": "b"})
    else:
        outcome = run(root + 'env_files = ["root.env"]\n', nested, files={"root.env": "PE_A=a\nPE_B=b\n"})
    assert_usage_error(outcome)


def test_s4_template_naming_its_own_variable_is_not_a_cycle(run: Runner) -> None:
    outcome = run(
        template("PE_USER", "{PE_VALUE}!"),
        template("PE_VALUE", "{PE_VALUE}:more"),
        shell={"PE_VALUE": "shell"},
    )
    assert_values(outcome, {"PE_VALUE": "shell:more", "PE_USER": "shell:more!"})


def test_s5_verbose_lists_the_skipped_entry(run: Runner) -> None:
    outcome = run(SKIPPED, DEPENDENT, shell={"PE_MODE": "shell"}, args=("--pytest-env-verbose",))
    assert_values(outcome, {"PE_MODE": "shell", "PE_STORE": "shell"})
    assert re.search(r"^\s*SKIP\s+PE_MODE=shell\b", outcome.stdout, re.MULTILINE), outcome.stdout


def test_s6_without_merge_nested_entries_apply_as_written(run: Runner) -> None:
    outcome = run(
        template("PE_VALUE", "{PE_BASE}") + 'PE_BASE = "new"\n',
        shell={"PE_BASE": "old"},
        merge=False,
    )
    assert_values(outcome, {"PE_VALUE": "old", "PE_BASE": "new"})


def test_s6_without_merge_nested_mutual_references_use_current_values(run: Runner) -> None:
    outcome = run(
        template("PE_A", "{PE_B}1") + template("PE_B", "{PE_A}2"),
        shell={"PE_A": "a", "PE_B": "b"},
        merge=False,
    )
    assert_values(outcome, {"PE_A": "b1", "PE_B": "b12"})
