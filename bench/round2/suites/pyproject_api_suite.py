from __future__ import annotations

import json
import os
import sys
from typing import TYPE_CHECKING

import pytest

from pyproject_api import SubprocessFrontend

if TYPE_CHECKING:
    from pathlib import Path

SEP = os.pathsep

BACKEND_SOURCE = '''
import importlib
import os


def _probe():
    out = []
    for name in filter(None, os.environ.get("PROBE_MODULES", "").split(",")):
        try:
            mod = importlib.import_module(name)
        except ImportError:
            out.append("missing_" + name)
        else:
            out.append("found_" + name + "_" + str(getattr(mod, "WHERE", "none")))
    return out


def get_requires_for_build_wheel(config_settings=None):
    return _probe()


def get_requires_for_build_sdist(config_settings=None):
    return _probe()


def get_requires_for_build_editable(config_settings=None):
    return _probe()
'''

HOOKS = ["get_requires_for_build_wheel", "get_requires_for_build_sdist", "get_requires_for_build_editable"]

SEP_NAMES = [
    f"back{SEP}end",
    f"{SEP}lead",
    f"trail{SEP}",
    f"a{SEP}{SEP}b",
    f"x{SEP}y{SEP}z",
    f"with space{SEP}end",
    f"b\u00e4ck{SEP}\u00ebnd",
]


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PYTHONPATH", raising=False)
    monkeypatch.delenv("PROBE_MODULES", raising=False)


def write_mod(directory: Path, name: str, where: str) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{name}.py").write_text(f"WHERE = {where!r}\n", encoding="utf-8")


def write_backend(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "build_tester.py").write_text(BACKEND_SOURCE, encoding="utf-8")


def write_pyproject(root: Path, backend_paths: list[str] | None) -> None:
    root.mkdir(parents=True, exist_ok=True)
    text = '[build-system]\nrequires = []\nbuild-backend = "build_tester"\n'
    if backend_paths is not None:
        text += f"backend-path = {json.dumps(backend_paths)}\n"
    (root / "pyproject.toml").write_text(text, encoding="utf-8")


def make_frontend(root: Path) -> SubprocessFrontend:
    return SubprocessFrontend(*SubprocessFrontend.create_args_from_folder(root)[:-1])


def probe(
    frontend: SubprocessFrontend,
    monkeypatch: pytest.MonkeyPatch,
    modules: list[str],
    hook: str = "get_requires_for_build_wheel",
) -> list[str]:
    monkeypatch.setenv("PROBE_MODULES", ",".join(modules))
    result = getattr(frontend, hook)()
    return [r.name for r in result.requires]


@pytest.mark.parametrize("name", SEP_NAMES)
def test_reported_case_variants(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    write_backend(tmp_path / name)
    write_mod(tmp_path / name, "mod_one", "one")
    write_pyproject(tmp_path, [name])
    assert probe(make_frontend(tmp_path), monkeypatch, ["mod_one"]) == ["found_mod_one_one"]


@pytest.mark.parametrize("hook", HOOKS)
def test_every_hook(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, hook: str) -> None:
    name = f"back{SEP}end"
    write_backend(tmp_path / name)
    write_mod(tmp_path / name, "mod_one", "one")
    write_pyproject(tmp_path, [name])
    assert probe(make_frontend(tmp_path), monkeypatch, ["mod_one"], hook) == ["found_mod_one_one"]


def test_repeated_calls_same_frontend(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name = f"back{SEP}end"
    write_backend(tmp_path / name)
    write_mod(tmp_path / name, "mod_one", "one")
    write_pyproject(tmp_path, [name])
    frontend = make_frontend(tmp_path)
    for hook in HOOKS * 2:
        assert probe(frontend, monkeypatch, ["mod_one"], hook) == ["found_mod_one_one"]


def test_relative_project_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name = f"back{SEP}end"
    project = tmp_path / "project"
    write_backend(project / name)
    write_mod(project / name, "mod_one", "one")
    write_pyproject(project, [name])
    monkeypatch.chdir(tmp_path)
    from pathlib import Path as P

    frontend = make_frontend(P("project"))
    assert probe(frontend, monkeypatch, ["mod_one"]) == ["found_mod_one_one"]


def test_relative_project_folder_below_sep_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from pathlib import Path as P

    project = tmp_path / f"pa{SEP}th" / "project"
    write_backend(project / "backend")
    write_mod(project / "backend", "mod_one", "one")
    write_pyproject(project, ["backend"])
    monkeypatch.chdir(tmp_path)
    frontend = make_frontend(P(f"pa{SEP}th") / "project")
    assert probe(frontend, monkeypatch, ["mod_one"]) == ["found_mod_one_one"]


def test_ordinary_backend_path_under_sep_checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = tmp_path / f"pa{SEP}th" / "project"
    write_backend(project / "backend")
    write_mod(project / "backend", "mod_one", "one")
    write_pyproject(project, ["backend"])
    assert probe(make_frontend(project), monkeypatch, ["mod_one"]) == ["found_mod_one_one"]


def test_sep_in_both_checkout_and_backend_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = tmp_path / f"pa{SEP}th" / "project"
    name = f"back{SEP}end"
    write_backend(project / name)
    write_mod(project / name, "mod_one", "one")
    write_pyproject(project, [name])
    assert probe(make_frontend(project), monkeypatch, ["mod_one"]) == ["found_mod_one_one"]


def test_nested_backend_path_with_sep_in_several_components(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rel = f"a{SEP}b/c{SEP}d/back{SEP}end"
    write_backend(tmp_path / "x" / "y")  # unrelated
    target = tmp_path / f"a{SEP}b" / f"c{SEP}d" / f"back{SEP}end"
    write_backend(target)
    write_mod(target, "mod_one", "one")
    write_pyproject(tmp_path, [rel])
    assert probe(make_frontend(tmp_path), monkeypatch, ["mod_one"]) == ["found_mod_one_one"]


def test_constructor_with_direct_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    d1 = tmp_path / f"one{SEP}x"
    d2 = tmp_path / f"two{SEP}y"
    write_backend(d2)
    write_mod(d1, "mod_one", "d1")
    write_mod(d2, "mod_two", "d2")
    frontend = SubprocessFrontend(tmp_path, (d1, d2), "build_tester", None, ())
    assert probe(frontend, monkeypatch, ["mod_one", "mod_two"]) == ["found_mod_one_d1", "found_mod_two_d2"]


def test_constructor_direct_path_not_split(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    d1 = tmp_path / f"one{SEP}x"
    write_backend(d1)
    write_mod(tmp_path / "one", "leak", "bad")
    write_mod(tmp_path / "x", "leak2", "bad")
    frontend = SubprocessFrontend(tmp_path, (d1,), "build_tester", None, ())
    assert probe(frontend, monkeypatch, ["leak", "leak2"]) == ["missing_leak", "missing_leak2"]


def test_multiple_paths_all_importable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    names = [f"a{SEP}1", f"b{SEP}2", "plain", f"c{SEP}{SEP}3"]
    for i, n in enumerate(names):
        write_mod(tmp_path / n, f"mod_{i}", str(i))
    write_backend(tmp_path / names[-1])
    write_pyproject(tmp_path, names)
    expected = [f"found_mod_{i}_{i}" for i in range(len(names))]
    assert probe(make_frontend(tmp_path), monkeypatch, [f"mod_{i}" for i in range(len(names))]) == expected


def test_backend_found_in_first_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    names = [f"a{SEP}1", f"b{SEP}2"]
    write_backend(tmp_path / names[0])
    write_mod(tmp_path / names[1], "mod_two", "2")
    write_pyproject(tmp_path, names)
    assert probe(make_frontend(tmp_path), monkeypatch, ["mod_two"]) == ["found_mod_two_2"]


def test_search_order_follows_listing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    names = [f"a{SEP}1", f"b{SEP}2", f"c{SEP}3"]
    for i, n in enumerate(names):
        write_mod(tmp_path / n, "shared", str(i))
    write_backend(tmp_path / names[0])
    write_pyproject(tmp_path, names)
    assert probe(make_frontend(tmp_path), monkeypatch, ["shared"]) == ["found_shared_0"]

    write_pyproject(tmp_path, list(reversed(names)))
    write_backend(tmp_path / names[2])
    assert probe(make_frontend(tmp_path), monkeypatch, ["shared"]) == ["found_shared_2"]


def test_backend_paths_ahead_of_pythonpath(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name = f"back{SEP}end"
    write_backend(tmp_path / name)
    write_mod(tmp_path / name, "shared", "bp")
    write_mod(tmp_path / "envA", "shared", "envA")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path / "envA"))
    write_pyproject(tmp_path, [name])
    assert probe(make_frontend(tmp_path), monkeypatch, ["shared"]) == ["found_shared_bp"]


def test_backend_paths_ahead_of_installed_modules(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name = f"back{SEP}end"
    write_backend(tmp_path / name)
    write_mod(tmp_path / name, "colorsys", "bp")
    write_pyproject(tmp_path, [name])
    assert probe(make_frontend(tmp_path), monkeypatch, ["colorsys"]) == ["found_colorsys_bp"]


def test_parts_of_name_not_importable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name = f"back{SEP}end"
    write_backend(tmp_path / name)
    write_mod(tmp_path / "back", "leak_a", "bad")
    write_mod(tmp_path / "end", "leak_b", "bad")
    write_pyproject(tmp_path, [name])
    result = probe(make_frontend(tmp_path), monkeypatch, ["leak_a", "leak_b"])
    assert result == ["missing_leak_a", "missing_leak_b"]


def test_project_folder_not_importable_unless_listed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (f"back{SEP}end", f"{SEP}lead", f"trail{SEP}", f"a{SEP}{SEP}b"):
        project = tmp_path / ("p" + str(abs(hash(name)) % 10000))
        write_backend(project / name)
        write_mod(project, "rootmod", "root")
        write_pyproject(project, [name])
        assert probe(make_frontend(project), monkeypatch, ["rootmod"]) == ["missing_rootmod"]


def test_project_folder_importable_when_listed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name = f"back{SEP}end"
    write_backend(tmp_path / name)
    write_mod(tmp_path, "rootmod", "root")
    write_pyproject(tmp_path, [name, "."])
    assert probe(make_frontend(tmp_path), monkeypatch, ["rootmod"]) == ["found_rootmod_root"]


def test_parent_pieces_of_checkout_not_importable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = tmp_path / f"pa{SEP}th" / "project"
    write_backend(project / "backend")
    write_mod(tmp_path / "pa", "leak_a", "bad")
    write_mod(project / "th", "leak_b", "bad")
    write_pyproject(project, ["backend"])
    assert probe(make_frontend(project), monkeypatch, ["leak_a", "leak_b"]) == ["missing_leak_a", "missing_leak_b"]


def test_pythonpath_kept_with_backend_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name = f"back{SEP}end"
    write_backend(tmp_path / name)
    write_mod(tmp_path / "envA", "env_a", "A")
    write_mod(tmp_path / "envB", "env_b", "B")
    monkeypatch.setenv("PYTHONPATH", SEP.join([str(tmp_path / "envA"), str(tmp_path / "envB")]))
    write_pyproject(tmp_path, [name])
    assert probe(make_frontend(tmp_path), monkeypatch, ["env_a", "env_b"]) == ["found_env_a_A", "found_env_b_B"]


def test_pythonpath_order_kept(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name = f"back{SEP}end"
    write_backend(tmp_path / name)
    write_mod(tmp_path / "envA", "shared", "A")
    write_mod(tmp_path / "envB", "shared", "B")
    monkeypatch.setenv("PYTHONPATH", SEP.join([str(tmp_path / "envA"), str(tmp_path / "envB")]))
    write_pyproject(tmp_path, [name])
    assert probe(make_frontend(tmp_path), monkeypatch, ["shared"]) == ["found_shared_A"]
    monkeypatch.setenv("PYTHONPATH", SEP.join([str(tmp_path / "envB"), str(tmp_path / "envA")]))
    assert probe(make_frontend(tmp_path), monkeypatch, ["shared"]) == ["found_shared_B"]


def test_pythonpath_without_backend_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_backend(tmp_path / "envA")
    write_mod(tmp_path / "envA", "env_a", "A")
    write_mod(tmp_path / "envB", "env_b", "B")
    monkeypatch.setenv("PYTHONPATH", SEP.join([str(tmp_path / "envA"), str(tmp_path / "envB")]))
    write_pyproject(tmp_path, None)
    assert probe(make_frontend(tmp_path), monkeypatch, ["env_a", "env_b"]) == ["found_env_a_A", "found_env_b_B"]


def test_empty_pythonpath_with_backend_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name = f"back{SEP}end"
    write_backend(tmp_path / name)
    write_mod(tmp_path / name, "mod_one", "one")
    write_mod(tmp_path, "rootmod", "root")
    monkeypatch.setenv("PYTHONPATH", "")
    write_pyproject(tmp_path, [name])
    assert probe(make_frontend(tmp_path), monkeypatch, ["mod_one", "rootmod"]) == [
        "found_mod_one_one",
        "missing_rootmod",
    ]


def test_caller_environment_untouched(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name = f"back{SEP}end"
    write_backend(tmp_path / name)
    write_mod(tmp_path / name, "mod_one", "one")
    write_mod(tmp_path / "envA", "env_a", "A")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path / "envA"))
    monkeypatch.setenv("PROBE_MODULES", "mod_one")
    write_pyproject(tmp_path, [name])
    frontend = make_frontend(tmp_path)
    env_before = dict(os.environ)
    path_before = list(sys.path)
    frontend.get_requires_for_build_wheel()
    frontend.get_requires_for_build_sdist()
    assert dict(os.environ) == env_before
    assert sys.path == path_before
    assert os.environ["PYTHONPATH"] == str(tmp_path / "envA")


def test_caller_pythonpath_stays_unset(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name = f"back{SEP}end"
    write_backend(tmp_path / name)
    write_pyproject(tmp_path, [name])
    path_before = list(sys.path)
    probe(make_frontend(tmp_path), monkeypatch, [])
    assert "PYTHONPATH" not in os.environ
    assert sys.path == path_before


def test_ordinary_backend_path_unchanged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_backend(tmp_path / "backend")
    write_mod(tmp_path / "backend", "mod_one", "one")
    write_mod(tmp_path, "rootmod", "root")
    write_pyproject(tmp_path, ["backend"])
    assert probe(make_frontend(tmp_path), monkeypatch, ["mod_one", "rootmod"]) == [
        "found_mod_one_one",
        "missing_rootmod",
    ]


def test_ordinary_multiple_paths_order(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_backend(tmp_path / "b1")
    write_mod(tmp_path / "b1", "shared", "1")
    write_mod(tmp_path / "b2", "shared", "2")
    write_mod(tmp_path / "b2", "only_two", "2")
    write_pyproject(tmp_path, ["b1", "b2"])
    assert probe(make_frontend(tmp_path), monkeypatch, ["shared", "only_two"]) == [
        "found_shared_1",
        "found_only_two_2",
    ]


def test_no_backend_path_uses_pythonpath(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_backend(tmp_path / "envA")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path / "envA"))
    write_pyproject(tmp_path, None)
    assert probe(make_frontend(tmp_path), monkeypatch, ["json"]) == ["found_json_none"]


def test_many_backend_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    count = 40
    names = [f"d{i}{SEP}x{i}" for i in range(count)]
    for i, n in enumerate(names):
        write_mod(tmp_path / n, f"mod_{i}", str(i))
        write_mod(tmp_path / n, "shared", str(i))
    write_backend(tmp_path / names[0])
    write_pyproject(tmp_path, names)
    modules = [f"mod_{i}" for i in range(count)] + ["shared"]
    expected = [f"found_mod_{i}_{i}" for i in range(count)] + ["found_shared_0"]
    assert probe(make_frontend(tmp_path), monkeypatch, modules) == expected


def test_deep_long_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    deep = tmp_path
    for i in range(6):
        deep = deep / f"level{i}{SEP}{'n' * 20}"
    write_backend(deep)
    write_mod(deep, "mod_one", "one")
    rel = deep.relative_to(tmp_path).as_posix()
    write_pyproject(tmp_path, [rel])
    assert probe(make_frontend(tmp_path), monkeypatch, ["mod_one"]) == ["found_mod_one_one"]


def test_sep_names_with_pythonpath_and_multiple(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    names = [f"{SEP}lead", f"trail{SEP}"]
    write_backend(tmp_path / names[0])
    write_mod(tmp_path / names[0], "shared", "lead")
    write_mod(tmp_path / names[1], "shared", "trail")
    write_mod(tmp_path / "envA", "shared", "env")
    write_mod(tmp_path / "envA", "env_only", "env")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path / "envA"))
    write_pyproject(tmp_path, names)
    assert probe(make_frontend(tmp_path), monkeypatch, ["shared", "env_only"]) == [
        "found_shared_lead",
        "found_env_only_env",
    ]


@pytest.mark.skipif(os.name == "nt", reason="colon is not a legal file name character on Windows")
def test_name_with_both_separator_kinds(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name = "a;b:c"
    write_backend(tmp_path / name)
    write_mod(tmp_path / name, "mod_one", "one")
    write_mod(tmp_path / "a", "leak_a", "bad")
    write_mod(tmp_path / "b", "leak_b", "bad")
    write_pyproject(tmp_path, [name])
    assert probe(make_frontend(tmp_path), monkeypatch, ["mod_one", "leak_a", "leak_b"]) == [
        "found_mod_one_one",
        "missing_leak_a",
        "missing_leak_b",
    ]
