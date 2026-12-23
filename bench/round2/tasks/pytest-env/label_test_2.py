from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest_env.plugin

PACKAGE_PARENT = str(Path(pytest_env.plugin.__file__).resolve().parents[1])
USAGE_ERROR = 4
TARGET = "packages/storage"
MERGE = "merge_nested = true\n"

DUMP_TEST = """
import json
import os
from pathlib import Path


def test_dump():
    Path(os.environ["DUMP_FILE"]).write_text(json.dumps(dict(os.environ)), encoding="utf-8")
"""

ROOT_HEADER = '[tool.pytest.ini_options]\npython_files = ["test_*.py"]\n[tool.pytest_env]\n'


def tpl(name, value, *, skip=False, transform=True):
    parts = [f'value = "{value}"']
    if transform:
        parts.append("transform = true")
    if skip:
        parts.append("skip_if_set = true")
    return f"{name} = {{ {', '.join(parts)} }}\n"


def make_project(tmp_path, root, tables=None, files=None):
    project = tmp_path / "project"
    (project / TARGET).mkdir(parents=True)
    (project / "pyproject.toml").write_text(ROOT_HEADER + root, encoding="utf-8")
    for rel, body in (tables or {}).items():
        directory = project / rel
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "pyproject.toml").write_text("[tool.pytest_env]\n" + body, encoding="utf-8")
    for rel, body in (files or {}).items():
        path = project / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    (project / TARGET / "test_dump.py").write_text(DUMP_TEST, encoding="utf-8")
    return project


def run(tmp_path, project, shell=None, args=(TARGET,)):
    dump = tmp_path / "dump.json"
    if dump.exists():
        dump.unlink()
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in {"PYTEST_ADDOPTS", "PYTEST_PLUGINS"} and not key.startswith("PE_")
    }
    env.update(shell or {})
    env.update(
        DUMP_FILE=str(dump),
        PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONPATH=os.pathsep.join(filter(None, [PACKAGE_PARENT, os.environ.get("PYTHONPATH")])),
    )
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "pytest_env.plugin", "-p", "no:cacheprovider", *args],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    values = json.loads(dump.read_text(encoding="utf-8")) if dump.exists() else None
    return result, values


def ok(result, values):
    assert result.returncode == 0, result.stdout + result.stderr
    assert values is not None, result.stdout + result.stderr
    return values


def usage_error(result, values):
    assert result.returncode == USAGE_ERROR, result.stdout + result.stderr
    assert values is None


def listed(output, action, key, value):
    expected = f"{key}={value}  (from "
    for line in output.splitlines():
        stripped = line.strip()
        if stripped.startswith(action + " ") and stripped[len(action):].lstrip().startswith(expected):
            return True
    return False


CYCLE_ROOT = MERGE + tpl("PE_SHARED", "{PE_STORAGE}", skip=True)
CYCLE_NESTED = {TARGET: tpl("PE_STORAGE", "{PE_SHARED}")}


def test_s1_shell_value_kept_and_skipped_template_not_a_cycle(tmp_path):
    project = make_project(tmp_path, CYCLE_ROOT, CYCLE_NESTED)
    values = ok(*run(tmp_path, project, {"PE_SHARED": "integration"}))
    assert values["PE_SHARED"] == "integration"
    assert values["PE_STORAGE"] == "integration"


def test_s1_empty_shell_value_counts_as_set(tmp_path):
    project = make_project(tmp_path, CYCLE_ROOT, CYCLE_NESTED)
    values = ok(*run(tmp_path, project, {"PE_SHARED": ""}))
    assert values["PE_SHARED"] == ""
    assert values["PE_STORAGE"] == ""


def test_s1_root_env_files_value_counts_as_set(tmp_path):
    root = MERGE + 'env_files = ["shared.env"]\n' + tpl("PE_SHARED", "{PE_STORAGE}", skip=True)
    project = make_project(tmp_path, root, CYCLE_NESTED, {"shared.env": "PE_SHARED=fromfile\n"})
    values = ok(*run(tmp_path, project, {"PE_SHARED": "shell"}))
    assert values["PE_SHARED"] == "fromfile"
    assert values["PE_STORAGE"] == "fromfile"


def test_s1_nested_env_files_value_counts_as_set(tmp_path):
    nested = {TARGET: 'env_files = ["local.env"]\n' + tpl("PE_STORAGE", "{PE_SHARED}")}
    project = make_project(tmp_path, CYCLE_ROOT, nested, {TARGET + "/local.env": "PE_SHARED=nestedfile\n"})
    values = ok(*run(tmp_path, project))
    assert values["PE_SHARED"] == "nestedfile"
    assert values["PE_STORAGE"] == "nestedfile"


def test_s1_cli_envfile_value_counts_as_set(tmp_path):
    project = make_project(tmp_path, CYCLE_ROOT, CYCLE_NESTED, {"cli.env": "PE_SHARED=fromcli\n"})
    values = ok(*run(tmp_path, project, args=("--envfile", "cli.env", TARGET)))
    assert values["PE_SHARED"] == "fromcli"
    assert values["PE_STORAGE"] == "fromcli"


def test_s1_cli_envfile_extending_config_files_counts_as_set(tmp_path):
    root = MERGE + 'env_files = ["other.env"]\n' + tpl("PE_SHARED", "{PE_STORAGE}", skip=True)
    files = {"other.env": "PE_OTHER=other\n", "cli.env": "PE_SHARED=fromcli\n"}
    project = make_project(tmp_path, root, CYCLE_NESTED, files)
    values = ok(*run(tmp_path, project, args=("--envfile", "+cli.env", TARGET)))
    assert values["PE_OTHER"] == "other"
    assert values["PE_SHARED"] == "fromcli"
    assert values["PE_STORAGE"] == "fromcli"


def test_s1_empty_env_file_value_counts_as_set(tmp_path):
    root = MERGE + 'env_files = ["shared.env"]\n' + tpl("PE_SHARED", "{PE_STORAGE}", skip=True)
    project = make_project(tmp_path, root, CYCLE_NESTED, {"shared.env": "PE_SHARED=\n"})
    values = ok(*run(tmp_path, project))
    assert values["PE_SHARED"] == ""
    assert values["PE_STORAGE"] == ""


def test_s1_node_id_target(tmp_path):
    project = make_project(tmp_path, CYCLE_ROOT, CYCLE_NESTED)
    values = ok(*run(tmp_path, project, {"PE_SHARED": "integration"}, args=(TARGET + "/test_dump.py::test_dump",)))
    assert values["PE_SHARED"] == "integration"
    assert values["PE_STORAGE"] == "integration"


def test_s2_skipped_entry_in_nested_table(tmp_path):
    root = MERGE + tpl("PE_STORAGE", "{PE_SHARED}")
    project = make_project(tmp_path, root, {TARGET: tpl("PE_SHARED", "{PE_STORAGE}", skip=True)})
    values = ok(*run(tmp_path, project, {"PE_SHARED": "x"}))
    assert values["PE_SHARED"] == "x"
    assert values["PE_STORAGE"] == "x"


def test_s2_entries_in_same_root_table(tmp_path):
    root = MERGE + tpl("PE_STORAGE", "{PE_SHARED}") + tpl("PE_SHARED", "{PE_STORAGE}", skip=True)
    project = make_project(tmp_path, root)
    values = ok(*run(tmp_path, project, {"PE_SHARED": "same"}))
    assert values["PE_SHARED"] == "same"
    assert values["PE_STORAGE"] == "same"


def test_s2_three_tables_require_reordering(tmp_path):
    root = MERGE + tpl("PE_C", "{PE_B}-c")
    tables = {"packages": tpl("PE_B", "{PE_A}-b"), TARGET: tpl("PE_A", "{PE_C}", skip=True)}
    project = make_project(tmp_path, root, tables)
    values = ok(*run(tmp_path, project, {"PE_A": "a"}))
    assert values["PE_A"] == "a"
    assert values["PE_B"] == "a-b"
    assert values["PE_C"] == "a-b-c"


def test_s2_written_order_requires_reordering(tmp_path):
    root = MERGE + tpl("PE_B", "{PE_C}-b") + tpl("PE_C", "{PE_A}-c") + tpl("PE_A", "{PE_B}", skip=True)
    project = make_project(tmp_path, root)
    values = ok(*run(tmp_path, project, {"PE_A": "a"}))
    assert values["PE_A"] == "a"
    assert values["PE_C"] == "a-c"
    assert values["PE_B"] == "a-c-b"


def test_s2_several_skipped_entries_forming_one_cycle(tmp_path):
    root = MERGE + tpl("PE_D", "{PE_A}{PE_B}{PE_C}") + tpl("PE_A", "{PE_B}", skip=True)
    tables = {"packages": tpl("PE_B", "{PE_C}", skip=True), TARGET: tpl("PE_C", "{PE_A}", skip=True)}
    project = make_project(tmp_path, root, tables)
    values = ok(*run(tmp_path, project, {"PE_A": "a", "PE_B": "b", "PE_C": "c"}))
    assert (values["PE_A"], values["PE_B"], values["PE_C"]) == ("a", "b", "c")
    assert values["PE_D"] == "abc"


def test_s2_two_independent_cycles_each_broken_by_a_skip(tmp_path):
    root = MERGE + tpl("PE_X", "{PE_Y}", skip=True) + tpl("PE_B", "{PE_A}-b")
    nested = {TARGET: tpl("PE_A", "{PE_B}", skip=True) + tpl("PE_Y", "{PE_X}-y")}
    project = make_project(tmp_path, root, nested)
    values = ok(*run(tmp_path, project, {"PE_X": "x", "PE_A": "a"}))
    assert values["PE_X"] == "x"
    assert values["PE_A"] == "a"
    assert values["PE_B"] == "a-b"
    assert values["PE_Y"] == "x-y"


def test_s2_format_spec_and_index_references_of_skipped_entries(tmp_path):
    root = MERGE + tpl("PE_A", "{PE_B:>{PE_W}}", skip=True) + tpl("PE_I", "{PE_J[0]}", skip=True)
    nested = {TARGET: tpl("PE_W", "{PE_A}") + tpl("PE_J", "{PE_I}x")}
    project = make_project(tmp_path, root, nested)
    values = ok(*run(tmp_path, project, {"PE_A": "5", "PE_I": "ab"}))
    assert values["PE_A"] == "5"
    assert values["PE_W"] == "5"
    assert values["PE_I"] == "ab"
    assert values["PE_J"] == "abx"


def test_s2_nested_skip_entry_replacing_root_entry(tmp_path):
    root = MERGE + tpl("PE_SHARED", "{PE_STORAGE}")
    nested = {TARGET: tpl("PE_SHARED", "{PE_STORAGE}", skip=True) + tpl("PE_STORAGE", "{PE_SHARED}")}
    project = make_project(tmp_path, root, nested)
    values = ok(*run(tmp_path, project, {"PE_SHARED": "x"}))
    assert values["PE_SHARED"] == "x"
    assert values["PE_STORAGE"] == "x"


def test_s3_unset_skip_template_applied_after_names(tmp_path):
    root = MERGE + tpl("PE_SHARED", "{PE_BASE}-s", skip=True)
    project = make_project(tmp_path, root, {TARGET: tpl("PE_BASE", "base")})
    values = ok(*run(tmp_path, project))
    assert values["PE_BASE"] == "base"
    assert values["PE_SHARED"] == "base-s"


def test_s3_unset_skip_template_cycle_is_usage_error(tmp_path):
    project = make_project(tmp_path, CYCLE_ROOT, CYCLE_NESTED)
    usage_error(*run(tmp_path, project))


def test_s3_real_cycle_still_error_when_other_entry_skipped(tmp_path):
    root = MERGE + tpl("PE_A", "{PE_B}") + tpl("PE_C", "{PE_A}", skip=True)
    project = make_project(tmp_path, root, {TARGET: tpl("PE_B", "{PE_A}")})
    usage_error(*run(tmp_path, project, {"PE_C": "c"}))


def test_s3_real_cycle_reached_from_skipped_entry_still_error(tmp_path):
    root = MERGE + tpl("PE_A", "{PE_B}", skip=True) + tpl("PE_B", "{PE_C}")
    project = make_project(tmp_path, root, {TARGET: tpl("PE_C", "{PE_B}")})
    usage_error(*run(tmp_path, project, {"PE_A": "a"}))


def test_s3_cycle_with_unset_skip_entry_while_another_is_skipped(tmp_path):
    root = MERGE + tpl("PE_A", "{PE_B}", skip=True) + tpl("PE_C", "{PE_A}", skip=True)
    project = make_project(tmp_path, root, {TARGET: tpl("PE_B", "{PE_A}")})
    usage_error(*run(tmp_path, project, {"PE_C": "c"}))


def test_s3_unset_skip_entry_depends_on_set_skip_entry(tmp_path):
    root = MERGE + tpl("PE_P", "{PE_Q}-p", skip=True)
    project = make_project(tmp_path, root, {TARGET: tpl("PE_Q", "{PE_P}", skip=True)})
    values = ok(*run(tmp_path, project, {"PE_Q": "q"}))
    assert values["PE_Q"] == "q"
    assert values["PE_P"] == "q-p"


def test_s4_non_skip_entries_with_set_variables_still_cycle(tmp_path):
    root = MERGE + tpl("PE_SHARED", "{PE_STORAGE}")
    project = make_project(tmp_path, root, CYCLE_NESTED)
    usage_error(*run(tmp_path, project, {"PE_SHARED": "x", "PE_STORAGE": "y"}))


def test_s4_nested_non_skip_entry_replacing_root_skip_entry_still_cycles(tmp_path):
    nested = {TARGET: tpl("PE_SHARED", "{PE_STORAGE}") + tpl("PE_STORAGE", "{PE_SHARED}")}
    project = make_project(tmp_path, CYCLE_ROOT, nested)
    usage_error(*run(tmp_path, project, {"PE_SHARED": "x"}))


def test_s4_non_skip_entry_with_set_variable_ordered_after_names(tmp_path):
    root = MERGE + tpl("PE_A", "{PE_B}-a")
    project = make_project(tmp_path, root, {TARGET: tpl("PE_B", "new")})
    values = ok(*run(tmp_path, project, {"PE_A": "olda", "PE_B": "oldb"}))
    assert values["PE_B"] == "new"
    assert values["PE_A"] == "new-a"


def test_s4_self_reference_is_not_a_cycle(tmp_path):
    root = CYCLE_ROOT + tpl("PE_SELF", "{PE_SELF}:x") + tpl("PE_KEEP", "{PE_KEEP}-z", skip=True)
    project = make_project(tmp_path, root, CYCLE_NESTED)
    values = ok(*run(tmp_path, project, {"PE_SELF": "base", "PE_KEEP": "keep", "PE_SHARED": "s"}))
    assert values["PE_SELF"] == "base:x"
    assert values["PE_KEEP"] == "keep"
    assert values["PE_STORAGE"] == "s"


def test_s5_verbose_lists_skip_with_shell_value(tmp_path):
    project = make_project(tmp_path, CYCLE_ROOT, CYCLE_NESTED)
    result, values = run(tmp_path, project, {"PE_SHARED": "integration"}, args=("--pytest-env-verbose", TARGET))
    values = ok(result, values)
    assert values["PE_STORAGE"] == "integration"
    assert listed(result.stdout, "SKIP", "PE_SHARED", "integration"), result.stdout
    assert listed(result.stdout, "SET", "PE_STORAGE", "integration"), result.stdout


def test_s5_verbose_lists_skip_with_env_file_value(tmp_path):
    root = MERGE + 'env_files = ["shared.env"]\n' + tpl("PE_SHARED", "{PE_STORAGE}", skip=True)
    project = make_project(tmp_path, root, CYCLE_NESTED, {"shared.env": "PE_SHARED=fromfile\n"})
    result, values = run(tmp_path, project, {"PE_SHARED": "shell"}, args=("--pytest-env-verbose", TARGET))
    ok(result, values)
    assert listed(result.stdout, "SKIP", "PE_SHARED", "fromfile"), result.stdout


def test_s5_verbose_lists_skip_with_empty_value(tmp_path):
    project = make_project(tmp_path, CYCLE_ROOT, CYCLE_NESTED)
    result, values = run(tmp_path, project, {"PE_SHARED": ""}, args=("--pytest-env-verbose", TARGET))
    ok(result, values)
    assert listed(result.stdout, "SKIP", "PE_SHARED", ""), result.stdout


def test_s6_without_merge_nested_entries_applied_in_written_order(tmp_path):
    root = tpl("PE_B", "{PE_A}-b") + tpl("PE_A", "a")
    project = make_project(tmp_path, root)
    values = ok(*run(tmp_path, project, {"PE_A": "old"}))
    assert values["PE_B"] == "old-b"
    assert values["PE_A"] == "a"


def test_s6_without_merge_nested_mutual_references_follow_written_order(tmp_path):
    root = tpl("PE_A", "{PE_B}") + tpl("PE_B", "{PE_A}x")
    project = make_project(tmp_path, root)
    values = ok(*run(tmp_path, project, {"PE_B": "s"}))
    assert values["PE_A"] == "s"
    assert values["PE_B"] == "sx"
