from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import pytest_env.plugin

PACKAGE_PARENT = str(Path(pytest_env.plugin.__file__).resolve().parents[1])

DUMP_TEST = """
import json
import os
from pathlib import Path


def test_dump():
    Path(os.environ["DUMP_FILE"]).write_text(json.dumps(dict(os.environ)), encoding="utf-8")
"""


class Result:
    def __init__(self, proc: subprocess.CompletedProcess, values: dict | None) -> None:
        self.rc = proc.returncode
        self.out = proc.stdout + proc.stderr
        self.stdout = proc.stdout
        self.values = values


def entry(name: str, value: str, skip: bool = False, transform: bool = True) -> str:
    parts = [f'value = "{value}"']
    if transform:
        parts.append("transform = true")
    if skip:
        parts.append("skip_if_set = true")
    return f"{name} = {{ {', '.join(parts)} }}\n"


def q(path: Path) -> str:
    return json.dumps(str(path))


def write_env_file(tmp_path: Path, name: str, content: str) -> Path:
    directory = tmp_path / "envs"
    directory.mkdir(exist_ok=True)
    path = directory / name
    path.write_text(content, encoding="utf-8")
    return path


def run(
    tmp_path: Path,
    root: str = "",
    nested: dict[str, str] | None = None,
    shell: dict[str, str] | None = None,
    args: tuple[str, ...] = (),
    merge: bool = True,
) -> Result:
    project = tmp_path / "project"
    storage = project / "packages" / "storage"
    storage.mkdir(parents=True)
    header = (
        "[tool.pytest.ini_options]\n"
        'python_files = ["test_*.py"]\n'
        "[tool.pytest_env]\n" + ("merge_nested = true\n" if merge else "")
    )
    (project / "pyproject.toml").write_text(header + root, encoding="utf-8")
    for rel, body in (nested or {}).items():
        directory = project / rel
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "pyproject.toml").write_text("[tool.pytest_env]\n" + body, encoding="utf-8")
    (storage / "test_dump.py").write_text(DUMP_TEST, encoding="utf-8")
    dump = tmp_path / "dump.json"
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in {"PYTEST_ADDOPTS", "PYTEST_PLUGINS"} and not key.startswith("PE_")
    }
    env.update(shell or {})
    env.update(
        DUMP_FILE=str(dump),
        PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
        PYTHONPATH=os.pathsep.join(filter(None, [PACKAGE_PARENT, os.environ.get("PYTHONPATH")])),
    )
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "pytest_env.plugin",
            "-p",
            "no:cacheprovider",
            *args,
            "packages/storage",
        ],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    values = json.loads(dump.read_text(encoding="utf-8")) if dump.exists() else None
    return Result(proc, values)


def assert_ok(res: Result) -> dict:
    assert res.rc == 0, res.out
    assert res.values is not None, res.out
    return res.values


def assert_cycle(res: Result) -> None:
    assert res.rc != 0, res.out
    assert res.values is None, res.out
    assert "cycle" in res.out.lower(), res.out


SHARED_SKIP = entry("PE_SHARED", "{PE_STORAGE}", skip=True)
STORAGE_REF = entry("PE_STORAGE", "{PE_SHARED}")


def test_reported_case_shell_value(tmp_path: Path) -> None:
    res = run(tmp_path, SHARED_SKIP, {"packages/storage": STORAGE_REF}, {"PE_SHARED": "integration"})
    values = assert_ok(res)
    assert values["PE_SHARED"] == "integration"
    assert values["PE_STORAGE"] == "integration"


def test_skip_entry_in_nested_table(tmp_path: Path) -> None:
    res = run(
        tmp_path,
        STORAGE_REF,
        {"packages/storage": SHARED_SKIP},
        {"PE_SHARED": "integration"},
    )
    values = assert_ok(res)
    assert values["PE_SHARED"] == "integration"
    assert values["PE_STORAGE"] == "integration"


@pytest.mark.parametrize("source", ["root_env_files", "nested_env_files", "other_nested_env_files", "cli"])
def test_value_from_env_file(tmp_path: Path, source: str) -> None:
    path = write_env_file(tmp_path, "x.env", "PE_SHARED=fromfile\n")
    root = SHARED_SKIP
    nested = STORAGE_REF
    args: tuple[str, ...] = ()
    middle = None
    if source == "root_env_files":
        root += f"env_files = [{q(path)}]\n"
    elif source == "nested_env_files":
        nested += f"env_files = [{q(path)}]\n"
    elif source == "other_nested_env_files":
        middle = f"env_files = [{q(path)}]\n"
    else:
        args = ("--envfile", str(path))
    tables = {"packages/storage": nested}
    if middle is not None:
        tables["packages"] = middle
    values = assert_ok(run(tmp_path, root, tables, args=args))
    assert values["PE_SHARED"] == "fromfile"
    assert values["PE_STORAGE"] == "fromfile"


def test_empty_string_from_shell_is_a_value(tmp_path: Path) -> None:
    res = run(tmp_path, SHARED_SKIP, {"packages/storage": STORAGE_REF}, {"PE_SHARED": ""})
    values = assert_ok(res)
    assert values["PE_SHARED"] == ""
    assert values["PE_STORAGE"] == ""


def test_empty_string_from_env_file_is_a_value(tmp_path: Path) -> None:
    path = write_env_file(tmp_path, "empty.env", 'PE_SHARED=""\n')
    res = run(
        tmp_path,
        SHARED_SKIP,
        {"packages/storage": STORAGE_REF},
        args=("--envfile", str(path)),
    )
    values = assert_ok(res)
    assert values["PE_SHARED"] == ""
    assert values["PE_STORAGE"] == ""


def test_three_level_tables(tmp_path: Path) -> None:
    res = run(
        tmp_path,
        SHARED_SKIP,
        {
            "packages": entry("PE_MID", "{PE_STORAGE}-mid"),
            "packages/storage": STORAGE_REF,
        },
        {"PE_SHARED": "integration"},
    )
    values = assert_ok(res)
    assert values["PE_SHARED"] == "integration"
    assert values["PE_STORAGE"] == "integration"
    assert values["PE_MID"] == "integration-mid"


def test_long_cycle_across_tables_broken_by_skip(tmp_path: Path) -> None:
    res = run(
        tmp_path,
        entry("PE_A", "{PE_B}", skip=True),
        {
            "packages": entry("PE_B", "{PE_C}-b"),
            "packages/storage": entry("PE_C", "{PE_A}-c"),
        },
        {"PE_A": "a"},
    )
    values = assert_ok(res)
    assert values["PE_A"] == "a"
    assert values["PE_C"] == "a-c"
    assert values["PE_B"] == "a-c-b"


def test_cycle_inside_single_table(tmp_path: Path) -> None:
    root = entry("PE_B", "{PE_A}-b") + entry("PE_A", "{PE_B}", skip=True)
    values = assert_ok(run(tmp_path, root, {"packages/storage": entry("PE_Z", "z")}, {"PE_A": "a"}))
    assert values["PE_A"] == "a"
    assert values["PE_B"] == "a-b"


def test_two_skipped_entries_referring_to_each_other(tmp_path: Path) -> None:
    res = run(
        tmp_path,
        entry("PE_A", "{PE_B}", skip=True),
        {"packages/storage": entry("PE_B", "{PE_A}", skip=True)},
        {"PE_A": "one", "PE_B": "two"},
    )
    values = assert_ok(res)
    assert values["PE_A"] == "one"
    assert values["PE_B"] == "two"


@pytest.mark.parametrize("which", ["PE_A", "PE_B"])
def test_two_skip_entries_only_one_set(tmp_path: Path, which: str) -> None:
    res = run(
        tmp_path,
        entry("PE_A", "{PE_B}", skip=True),
        {"packages/storage": entry("PE_B", "{PE_A}", skip=True)},
        {which: "given"},
    )
    values = assert_ok(res)
    assert values["PE_A"] == "given"
    assert values["PE_B"] == "given"


def test_skipped_template_naming_unknown_variable(tmp_path: Path) -> None:
    res = run(
        tmp_path,
        entry("PE_S", "{PE_NOT_DEFINED_ANYWHERE}", skip=True),
        {"packages/storage": entry("PE_T", "{PE_S}!")},
        {"PE_S": "kept"},
    )
    values = assert_ok(res)
    assert values["PE_S"] == "kept"
    assert values["PE_T"] == "kept!"


def test_skipped_reference_inside_format_spec(tmp_path: Path) -> None:
    res = run(
        tmp_path,
        entry("PE_S", "{PE_T:{PE_W}}", skip=True),
        {"packages/storage": entry("PE_W", "{PE_S}") + entry("PE_T", "x", transform=False)},
        {"PE_S": "5"},
    )
    values = assert_ok(res)
    assert values["PE_S"] == "5"
    assert values["PE_W"] == "5"


def test_many_skipped_pairs(tmp_path: Path) -> None:
    count = 20
    root = ""
    storage = ""
    shell = {}
    for i in range(count):
        shell[f"PE_S{i}"] = f"v{i}"
        if i % 2:
            root += entry(f"PE_S{i}", f"{{PE_T{i}}}", skip=True)
            storage += entry(f"PE_T{i}", f"{{PE_S{i}}}")
        else:
            storage += entry(f"PE_S{i}", f"{{PE_T{i}}}", skip=True)
            root += entry(f"PE_T{i}", f"{{PE_S{i}}}")
    values = assert_ok(run(tmp_path, root, {"packages/storage": storage}, shell))
    for i in range(count):
        assert values[f"PE_S{i}"] == f"v{i}"
        assert values[f"PE_T{i}"] == f"v{i}"


@pytest.mark.parametrize("layout", ["modulo", "reversed"])
def test_long_chain_closed_by_skipped_entry(tmp_path: Path, layout: str) -> None:
    size = 30
    tables = ["", "packages", "packages/storage"]
    bodies = {t: "" for t in tables}
    for i in range(size):
        ref = f"{{PE_V{i + 1}}}" if i < size - 1 else "{PE_LOOP}"
        slot = i % 3 if layout == "modulo" else 2 - (i % 3)
        bodies[tables[slot]] += entry(f"PE_V{i}", f"{ref}.{i}")
    bodies[""] += entry("PE_LOOP", "{PE_V0}", skip=True)
    nested = {k: v for k, v in bodies.items() if k and v}
    values = assert_ok(run(tmp_path, bodies[""], nested, {"PE_LOOP": "kept"}))
    expected = "kept"
    for i in range(size - 1, -1, -1):
        expected = f"{expected}.{i}"
        assert values[f"PE_V{i}"] == expected
    assert values["PE_LOOP"] == "kept"


def test_unset_skip_entry_cycle_still_error(tmp_path: Path) -> None:
    res = run(tmp_path, SHARED_SKIP, {"packages/storage": STORAGE_REF})
    assert_cycle(res)


def test_non_skip_entry_with_existing_value_still_counts(tmp_path: Path) -> None:
    res = run(
        tmp_path,
        entry("PE_SHARED", "{PE_STORAGE}"),
        {"packages/storage": STORAGE_REF},
        {"PE_SHARED": "integration"},
    )
    assert_cycle(res)


@pytest.mark.parametrize("size", [2, 3])
def test_real_cycle_with_other_skipped_entries(tmp_path: Path, size: int) -> None:
    root = SHARED_SKIP
    storage = STORAGE_REF
    names = [f"PE_C{i}" for i in range(size)]
    tables = ["", "packages/storage", "packages"]
    bodies = {"": root, "packages/storage": storage, "packages": ""}
    for i, name in enumerate(names):
        bodies[tables[i % 3]] += entry(name, f"{{{names[(i + 1) % size]}}}")
    nested = {k: v for k, v in bodies.items() if k and v}
    res = run(tmp_path, bodies[""], nested, {"PE_SHARED": "integration"})
    assert_cycle(res)


def test_self_reference_is_not_a_cycle(tmp_path: Path) -> None:
    root = entry("PE_SELF", "{PE_SELF}-x") + entry("PE_KEPT", "{PE_KEPT}-y", skip=True)
    res = run(
        tmp_path,
        root,
        {"packages/storage": entry("PE_OTHER", "{PE_SELF}")},
        {"PE_SELF": "a", "PE_KEPT": "k"},
    )
    values = assert_ok(res)
    assert values["PE_SELF"] == "a-x"
    assert values["PE_OTHER"] == "a-x"
    assert values["PE_KEPT"] == "k"


def test_templates_see_final_values_regardless_of_position(tmp_path: Path) -> None:
    root = entry("PE_A", "{PE_B}-a") + entry("PE_C", "c", transform=False) + entry("PE_X", "x", transform=False)
    nested = {
        "packages": entry("PE_B", "{PE_C}-b"),
        "packages/storage": entry("PE_Y", "{PE_X}-y") + entry("PE_Z", "{PE_Y}-z"),
    }
    values = assert_ok(run(tmp_path, root, nested))
    assert values["PE_A"] == "c-b-a"
    assert values["PE_B"] == "c-b"
    assert values["PE_Z"] == "x-y-z"


def test_templates_see_final_values_with_skips_and_overrides(tmp_path: Path) -> None:
    root = entry("PE_S", "{PE_T}-s", skip=True) + entry("PE_USER", "{PE_KEPT}+", transform=True)
    nested = {
        "packages/storage": entry("PE_T", "new", transform=False) + entry("PE_KEPT", "{PE_USER2}", skip=True),
        "packages": entry("PE_USER2", "ignored", transform=False),
    }
    values = assert_ok(run(tmp_path, root, nested, {"PE_T": "old", "PE_KEPT": "kept"}))
    assert values["PE_T"] == "new"
    assert values["PE_S"] == "new-s"
    assert values["PE_KEPT"] == "kept"
    assert values["PE_USER"] == "kept+"


def test_unset_skip_entry_still_expanded_after_references(tmp_path: Path) -> None:
    res = run(
        tmp_path,
        entry("PE_S", "{PE_T}-s", skip=True),
        {"packages/storage": entry("PE_T", "{PE_U}-t"), "packages": entry("PE_U", "u", transform=False)},
    )
    values = assert_ok(res)
    assert values["PE_S"] == "u-t-s"


def test_verbose_lists_skipped_entry(tmp_path: Path) -> None:
    res = run(
        tmp_path,
        SHARED_SKIP,
        {"packages/storage": STORAGE_REF},
        {"PE_SHARED": "integration"},
        args=("--pytest-env-verbose",),
    )
    values = assert_ok(res)
    assert values["PE_STORAGE"] == "integration"
    lines = res.stdout.splitlines()
    assert any("SKIP" in line and "PE_SHARED" in line and "integration" in line for line in lines), res.out
    assert any("SET" in line and "SKIP" not in line and "PE_STORAGE" in line for line in lines), res.out


def test_verbose_skipped_entry_from_env_file(tmp_path: Path) -> None:
    path = write_env_file(tmp_path, "v.env", "PE_SHARED=fromfile\n")
    res = run(
        tmp_path,
        SHARED_SKIP,
        {"packages/storage": STORAGE_REF},
        args=("--pytest-env-verbose", "--envfile", str(path)),
    )
    assert_ok(res)
    assert any(
        "SKIP" in line and "PE_SHARED" in line and "fromfile" in line for line in res.stdout.splitlines()
    ), res.out


def test_without_merge_nested_entries_apply_in_written_order(tmp_path: Path) -> None:
    root = (
        entry("PE_B", "{PE_A}")
        + entry("PE_A", "x", transform=False)
        + entry("PE_C", "c1", transform=False)
        + entry("PE_D", "{PE_C}")
    )
    values = assert_ok(run(tmp_path, root, {"packages/storage": entry("PE_N", "n", transform=False)}, {"PE_A": "old"}, merge=False))
    assert values["PE_B"] == "old"
    assert values["PE_A"] == "x"
    assert values["PE_D"] == "c1"
    assert "PE_N" not in values


def test_without_merge_nested_skip_if_set_keeps_value(tmp_path: Path) -> None:
    root = entry("PE_S", "{PE_T}", skip=True) + entry("PE_T", "t", transform=False)
    values = assert_ok(run(tmp_path, root, shell={"PE_S": "kept"}, merge=False))
    assert values["PE_S"] == "kept"
    assert values["PE_T"] == "t"
