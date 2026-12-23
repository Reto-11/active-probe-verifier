from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

from pyproject_api import SubprocessFrontend

SEP = os.pathsep

BACKEND = r'''
import importlib
import json
import os


def _report(config_settings):
    config_settings = config_settings or {}
    report = config_settings.get("report")
    if not report:
        return
    probes = {}
    for name in config_settings.get("probe", "").split(","):
        if not name:
            continue
        try:
            module = importlib.import_module(name)
        except ImportError:
            probes[name] = None
        else:
            probes[name] = getattr(module, "VALUE", "<no value>")
    with open(report, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(probes) + "\n")


def _touch(directory, name):
    with open(os.path.join(directory, name), "wb"):
        pass
    return name


def get_requires_for_build_wheel(config_settings=None):
    _report(config_settings)
    return ["probe-wheel"]


def get_requires_for_build_sdist(config_settings=None):
    _report(config_settings)
    return ["probe-sdist"]


def get_requires_for_build_editable(config_settings=None):
    _report(config_settings)
    return ["probe-editable"]


def prepare_metadata_for_build_wheel(metadata_directory, config_settings=None):
    _report(config_settings)
    name = "probe-1.0.dist-info"
    os.makedirs(os.path.join(metadata_directory, name), exist_ok=True)
    with open(os.path.join(metadata_directory, name, "METADATA"), "w", encoding="utf-8") as handle:
        handle.write("Metadata-Version: 2.1\nName: probe\nVersion: 1.0\n")
    return name


def build_wheel(wheel_directory, config_settings=None, metadata_directory=None):
    _report(config_settings)
    return _touch(wheel_directory, "probe-1.0-py3-none-any.whl")


def build_sdist(sdist_directory, config_settings=None):
    _report(config_settings)
    return _touch(sdist_directory, "probe-1.0.tar.gz")


def build_editable(wheel_directory, config_settings=None, metadata_directory=None):
    _report(config_settings)
    return _touch(wheel_directory, "probe-1.0-0.editable-py3-none-any.whl")
'''

OBJECT_BACKEND = r'''
class _Backend:
    def get_requires_for_build_wheel(self, config_settings=None):
        return ["probe-object"]


backend = _Backend()
'''

DECOY_BACKEND = r'''
def get_requires_for_build_wheel(config_settings=None):
    return ["decoy"]
'''


def _write_module(directory: Path, name: str, value: str) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{name}.py").write_text(f"VALUE = {value!r}\n", encoding="utf-8")


def _write_backend(directory: Path, source: str = BACKEND, module: str = "s_probe_backend") -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{module}.py").write_text(source, encoding="utf-8")


def _write_project(root: Path, backend_paths, build_backend: str = "s_probe_backend") -> Path:
    root.mkdir(parents=True, exist_ok=True)
    lines = ["[build-system]", "requires = []", f"build-backend = {json.dumps(build_backend)}"]
    if backend_paths is not None:
        lines.append(f"backend-path = {json.dumps(list(backend_paths))}")
    (root / "pyproject.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return root


def _from_folder(folder: Path) -> SubprocessFrontend:
    return SubprocessFrontend(*SubprocessFrontend.create_args_from_folder(folder)[:-1])


def _settings(report: Path, names) -> dict:
    return {"report": str(report), "probe": ",".join(names)}


def _last(report: Path) -> dict:
    return json.loads(report.read_text(encoding="utf-8").splitlines()[-1])


def _probe(frontend: SubprocessFrontend, tmp_path: Path, names) -> dict:
    report = tmp_path / "report.jsonl"
    result = frontend.get_requires_for_build_wheel(config_settings=_settings(report, names))
    assert [requirement.name for requirement in result.requires] == ["probe-wheel"]
    return _last(report)


def _in_tree_project(tmp_path: Path, name: str) -> Path:
    root = _write_project(tmp_path / "proj", [name])
    _write_backend(root / name)
    _write_module(root / name, "s_inside", "inside")
    _write_module(root, "s_root_mod", "root")
    return root


@pytest.mark.parametrize(
    "name",
    [f"back{SEP}end", f"{SEP}backend", f"backend{SEP}", f"a{SEP}b{SEP}c", f"{SEP}{SEP}"],
    ids=["middle", "leading", "trailing", "multiple", "only-separators"],
)
def test_s1_separator_anywhere_in_backend_path(tmp_path: Path, name: str) -> None:
    root = _in_tree_project(tmp_path, name)
    assert _probe(_from_folder(root), tmp_path, ["s_inside"]) == {"s_inside": "inside"}


HOOKS = {
    "get_requires_for_build_wheel": ["probe-wheel"],
    "get_requires_for_build_sdist": ["probe-sdist"],
    "get_requires_for_build_editable": ["probe-editable"],
    "prepare_metadata_for_build_wheel": ["probe-1.0.dist-info"],
    "build_wheel": ["probe-1.0-py3-none-any.whl"],
    "build_sdist": ["probe-1.0.tar.gz"],
    "build_editable": ["probe-1.0-0.editable-py3-none-any.whl"],
}


@pytest.mark.parametrize(("hook", "expected"), list(HOOKS.items()), ids=list(HOOKS))
def test_s1_every_hook_loads_backend_from_separator_path(tmp_path: Path, hook: str, expected: list) -> None:
    root = _in_tree_project(tmp_path, f"in{SEP}tree")
    frontend = _from_folder(root)
    report = tmp_path / "report.jsonl"
    settings = _settings(report, ["s_inside"])
    method = getattr(frontend, hook)
    if hook.startswith("get_requires"):
        got = [requirement.name for requirement in method(config_settings=settings).requires]
    else:
        out = tmp_path / "out"
        out.mkdir()
        method(out, config_settings=settings)
        got = sorted(path.name for path in out.iterdir())
    assert got == expected
    assert _last(report) == {"s_inside": "inside"}


def test_s1_repeated_calls_on_one_frontend(tmp_path: Path) -> None:
    root = _in_tree_project(tmp_path, f"re{SEP}peat")
    frontend = _from_folder(root)
    for _ in range(3):
        assert _probe(frontend, tmp_path, ["s_inside"]) == {"s_inside": "inside"}
    report = tmp_path / "report.jsonl"
    result = frontend.get_requires_for_build_sdist(config_settings=_settings(report, ["s_inside"]))
    assert [requirement.name for requirement in result.requires] == ["probe-sdist"]
    assert _last(report) == {"s_inside": "inside"}
    assert _probe(frontend, tmp_path, ["s_inside"]) == {"s_inside": "inside"}


@pytest.mark.parametrize("entry", ["backend", f"in{SEP}tree"], ids=["plain-entry", "separator-entry"])
def test_s1_project_location_contains_separator(tmp_path: Path, entry: str) -> None:
    root = _write_project(tmp_path / f"pro{SEP}ject", [entry])
    _write_backend(root / entry)
    _write_module(root / entry, "s_inside", "inside")
    frontend = _from_folder(root)
    assert _probe(frontend, tmp_path, ["s_inside"]) == {"s_inside": "inside"}
    assert _probe(frontend, tmp_path, ["s_inside"]) == {"s_inside": "inside"}


@pytest.mark.parametrize(
    ("folder", "entry"),
    [("proj", f"in{SEP}tree"), (f"pro{SEP}ject", "backend")],
    ids=["separator-in-entry", "separator-in-folder"],
)
def test_s1_relative_project_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, folder: str, entry: str) -> None:
    root = _write_project(tmp_path / folder, [entry])
    _write_backend(root / entry)
    _write_module(root / entry, "s_inside", "inside")
    monkeypatch.chdir(tmp_path)
    frontend = _from_folder(Path(folder))
    assert _probe(frontend, tmp_path, ["s_inside"]) == {"s_inside": "inside"}
    out = tmp_path / "out"
    out.mkdir()
    frontend.build_wheel(out, config_settings=_settings(tmp_path / "report.jsonl", ["s_inside"]))
    assert _last(tmp_path / "report.jsonl") == {"s_inside": "inside"}


def test_s1_constructor_paths_outside_project(tmp_path: Path) -> None:
    root = tmp_path / "proj"
    root.mkdir()
    backend_dir = tmp_path / f"out{SEP}side"
    _write_backend(backend_dir)
    _write_module(backend_dir, "s_inside", "inside")
    frontend = SubprocessFrontend(root, (backend_dir,), "s_probe_backend", None, ())
    assert _probe(frontend, tmp_path, ["s_inside"]) == {"s_inside": "inside"}


def test_s1_backend_object_in_separator_path(tmp_path: Path) -> None:
    name = f"obj{SEP}dir"
    root = _write_project(tmp_path / "proj", [name], build_backend="s_obj_backend:backend")
    _write_backend(root / name, OBJECT_BACKEND, "s_obj_backend")
    result = _from_folder(root).get_requires_for_build_wheel()
    assert [requirement.name for requirement in result.requires] == ["probe-object"]


def test_s1_frontends_keep_their_own_backend_paths(tmp_path: Path) -> None:
    name = f"sh{SEP}ared"
    frontends = {}
    for label in ("first", "second"):
        root = _write_project(tmp_path / label, [name])
        _write_backend(root / name)
        _write_module(root / name, "s_which", label)
        frontends[label] = _from_folder(root)
    for label in ("first", "second", "first"):
        assert _probe(frontends[label], tmp_path, ["s_which"]) == {"s_which": label}


def test_s2_all_paths_importable_in_listed_order(tmp_path: Path) -> None:
    names = [f"one{SEP}a", "two", f"thr{SEP}ee"]
    root = _write_project(tmp_path / "proj", names)
    for index, name in enumerate(names):
        _write_module(root / name, f"s_only_{index}", name)
        _write_module(root / name, "s_all", name)
        if index:
            _write_module(root / name, "s_late", name)
    _write_backend(root / names[2])
    got = _probe(_from_folder(root), tmp_path, ["s_only_0", "s_only_1", "s_only_2", "s_all", "s_late"])
    assert got == {
        "s_only_0": names[0],
        "s_only_1": names[1],
        "s_only_2": names[2],
        "s_all": names[0],
        "s_late": names[1],
    }


def test_s2_backend_paths_ahead_of_caller_pythonpath(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name = f"bk{SEP}x"
    root = _write_project(tmp_path / "proj", [name])
    _write_backend(root / name)
    _write_module(root / name, "s_shared", "backend")
    caller = tmp_path / "caller"
    _write_backend(caller, DECOY_BACKEND)
    _write_module(caller, "s_shared", "caller")
    _write_module(caller, "s_caller_only", "caller")
    monkeypatch.setenv("PYTHONPATH", str(caller))
    got = _probe(_from_folder(root), tmp_path, ["s_shared", "s_caller_only"])
    assert got == {"s_shared": "backend", "s_caller_only": "caller"}


def test_s2_backend_paths_ahead_of_installed_packages(tmp_path: Path) -> None:
    name = f"bk{SEP}x"
    root = _write_project(tmp_path / "proj", [name])
    _write_backend(root / name)
    _write_module(root / name, "packaging", "shadow")
    assert _probe(_from_folder(root), tmp_path, ["packaging"]) == {"packaging": "shadow"}


@pytest.mark.parametrize("reverse", [False, True], ids=["a-first", "b-first"])
def test_s2_constructor_order_is_respected(tmp_path: Path, reverse: bool) -> None:
    root = tmp_path / "proj"
    root.mkdir()
    first = tmp_path / f"a{SEP}1"
    second = tmp_path / f"b{SEP}2"
    _write_backend(first)
    _write_module(first, "s_shared", "a")
    _write_module(second, "s_shared", "b")
    _write_module(second, "s_b_only", "b")
    paths = (second, first) if reverse else (first, second)
    frontend = SubprocessFrontend(root, paths, "s_probe_backend", None, ())
    got = _probe(frontend, tmp_path, ["s_shared", "s_b_only"])
    assert got == {"s_shared": "b" if reverse else "a", "s_b_only": "b"}


@pytest.mark.parametrize(
    "name",
    [f"left{SEP}right", f"{SEP}lead", f"trail{SEP}"],
    ids=["middle", "leading", "trailing"],
)
def test_s3_parts_around_separator_not_searched(tmp_path: Path, name: str) -> None:
    root = _in_tree_project(tmp_path, name)
    for part in ("left", "right", "lead", "trail"):
        _write_module(root / part, f"s_{part}_mod", part)
        _write_module(tmp_path / part, f"s_{part}_outer", part)
    names = ["s_inside", "s_root_mod"]
    for part in ("left", "right", "lead", "trail"):
        names += [f"s_{part}_mod", f"s_{part}_outer"]
    got = _probe(_from_folder(root), tmp_path, names)
    expected = dict.fromkeys(names)
    expected["s_inside"] = "inside"
    assert got == expected


def test_s3_parts_of_project_location_not_searched(tmp_path: Path) -> None:
    root = _write_project(tmp_path / f"pro{SEP}ject", ["backend"])
    _write_backend(root / "backend")
    _write_module(root / "backend", "s_inside", "inside")
    _write_module(root, "s_root_mod", "root")
    _write_module(tmp_path / "pro", "s_pro_mod", "pro")
    _write_module(root / "ject" / "backend", "s_ject_mod", "ject")
    _write_module(tmp_path / "ject" / "backend", "s_ject_outer", "ject")
    names = ["s_inside", "s_root_mod", "s_pro_mod", "s_ject_mod", "s_ject_outer"]
    got = _probe(_from_folder(root), tmp_path, names)
    assert got == {"s_inside": "inside", "s_root_mod": None, "s_pro_mod": None, "s_ject_mod": None, "s_ject_outer": None}


@pytest.mark.parametrize("caller_pythonpath", [None, ""], ids=["unset", "empty"])
def test_s3_project_folder_not_importable_unless_listed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caller_pythonpath
) -> None:
    if caller_pythonpath is None:
        monkeypatch.delenv("PYTHONPATH", raising=False)
    else:
        monkeypatch.setenv("PYTHONPATH", caller_pythonpath)
    root = _in_tree_project(tmp_path, f"back{SEP}end")
    got = _probe(_from_folder(root), tmp_path, ["s_inside", "s_root_mod"])
    assert got == {"s_inside": "inside", "s_root_mod": None}


def test_s3_project_folder_importable_when_listed(tmp_path: Path) -> None:
    name = f"back{SEP}end"
    root = _write_project(tmp_path / "proj", [name, "."])
    _write_backend(root / name)
    _write_module(root / name, "s_inside", "inside")
    _write_module(root, "s_root_mod", "root")
    got = _probe(_from_folder(root), tmp_path, ["s_inside", "s_root_mod"])
    assert got == {"s_inside": "inside", "s_root_mod": "root"}


@pytest.mark.parametrize("with_backend_path", [True, False], ids=["with-backend-path", "without-backend-path"])
def test_s4_caller_pythonpath_entries_importable_in_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, with_backend_path: bool
) -> None:
    first = tmp_path / "pp1"
    second = tmp_path / "pp2"
    _write_module(first, "s_pp", "first")
    _write_module(first, "s_pp_first", "first")
    _write_module(second, "s_pp", "second")
    _write_module(second, "s_pp_second", "second")
    monkeypatch.setenv("PYTHONPATH", SEP.join([str(first), str(second)]))
    if with_backend_path:
        name = f"bk{SEP}x"
        root = _write_project(tmp_path / "proj", [name])
        _write_backend(root / name)
    else:
        root = _write_project(tmp_path / "proj", None)
        _write_backend(second)
    got = _probe(_from_folder(root), tmp_path, ["s_pp", "s_pp_first", "s_pp_second"])
    assert got == {"s_pp": "first", "s_pp_first": "first", "s_pp_second": "second"}


@pytest.mark.parametrize("caller_pythonpath", [True, False], ids=["pythonpath-set", "pythonpath-unset"])
def test_s4_caller_environment_and_sys_path_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caller_pythonpath: bool
) -> None:
    if caller_pythonpath:
        caller = tmp_path / "caller"
        _write_module(caller, "s_caller_only", "caller")
        monkeypatch.setenv("PYTHONPATH", str(caller))
    else:
        monkeypatch.delenv("PYTHONPATH", raising=False)
    root = _in_tree_project(tmp_path, f"bk{SEP}x")
    env_before = dict(os.environ)
    path_before = list(sys.path)
    frontend = _from_folder(root)
    assert _probe(frontend, tmp_path, ["s_inside"]) == {"s_inside": "inside"}
    out = tmp_path / "out"
    out.mkdir()
    frontend.build_sdist(out, config_settings=_settings(tmp_path / "report.jsonl", ["s_inside"]))
    assert _probe(frontend, tmp_path, ["s_inside"]) == {"s_inside": "inside"}
    assert dict(os.environ) == env_before
    assert sys.path == path_before


def test_s5_ordinary_backend_path_keeps_working(tmp_path: Path) -> None:
    root = _in_tree_project(tmp_path, "backend")
    frontend = _from_folder(root)
    assert _probe(frontend, tmp_path, ["s_inside", "s_root_mod"]) == {"s_inside": "inside", "s_root_mod": None}
    out = tmp_path / "out"
    out.mkdir()
    frontend.build_wheel(out, config_settings=_settings(tmp_path / "report.jsonl", ["s_inside"]))
    assert sorted(path.name for path in out.iterdir()) == ["probe-1.0-py3-none-any.whl"]


def test_s5_several_ordinary_backend_paths_in_order(tmp_path: Path) -> None:
    names = ["first", "second"]
    root = _write_project(tmp_path / "proj", names)
    _write_backend(root / "second")
    _write_module(root / "first", "s_shared", "first")
    _write_module(root / "second", "s_shared", "second")
    _write_module(root / "second", "s_second_only", "second")
    got = _probe(_from_folder(root), tmp_path, ["s_shared", "s_second_only"])
    assert got == {"s_shared": "first", "s_second_only": "second"}


def test_s5_no_backend_path_keeps_working(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    installed = tmp_path / "installed"
    _write_backend(installed)
    _write_module(installed, "s_installed", "installed")
    monkeypatch.setenv("PYTHONPATH", str(installed))
    root = _write_project(tmp_path / "proj", None)
    frontend = _from_folder(root)
    assert _probe(frontend, tmp_path, ["s_installed"]) == {"s_installed": "installed"}
    out = tmp_path / "out"
    out.mkdir()
    frontend.build_sdist(out, config_settings=_settings(tmp_path / "report.jsonl", ["s_installed"]))
    assert sorted(path.name for path in out.iterdir()) == ["probe-1.0.tar.gz"]
