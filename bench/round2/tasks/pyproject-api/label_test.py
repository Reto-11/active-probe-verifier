from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

from pyproject_api import SubprocessFrontend

SEP = os.pathsep

REPORTER = """
import importlib


def get_requires_for_build_wheel(config_settings=None):
    found = [TAG]
    for name in NAMES:
        try:
            found.append(importlib.import_module(name).WHERE)
        except ImportError:
            found.append("missing")
    return found
"""

HOOKS = """
import os


def get_requires_for_build_wheel(config_settings=None):
    return ["for-wheel"]


def get_requires_for_build_sdist(config_settings=None):
    return ["for-sdist"]


def prepare_metadata_for_build_wheel(metadata_directory, config_settings=None):
    name = "demo-1.0.dist-info"
    os.makedirs(os.path.join(metadata_directory, name))
    with open(os.path.join(metadata_directory, name, "METADATA"), "w") as handler:
        handler.write("Metadata-Version: 2.1\\nName: demo\\nVersion: 1.0\\n")
    return name


def _write(directory, name):
    if not os.path.isdir(directory):
        os.makedirs(directory)
    with open(os.path.join(directory, name), "w") as handler:
        handler.write("content")
    return name


def build_wheel(wheel_directory, config_settings=None, metadata_directory=None):
    return _write(wheel_directory, "demo-1.0-py3-none-any.whl")


def build_sdist(sdist_directory, config_settings=None):
    return _write(sdist_directory, "demo-1.0.tar.gz")
"""


@pytest.fixture(autouse=True)
def _clean_python_path(monkeypatch):
    monkeypatch.delenv("PYTHONPATH", raising=False)


def write_project(root, entries, backend="build_tester"):
    root.mkdir(parents=True, exist_ok=True)
    lines = ["[build-system]", "requires = []", f"build-backend = {json.dumps(backend)}"]
    if entries is not None:
        lines.append(f"backend-path = {json.dumps(entries)}")
    (root / "pyproject.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_reporter(folder, tag="real", names=()):
    folder.mkdir(parents=True, exist_ok=True)
    content = f"TAG = {tag!r}\nNAMES = {list(names)!r}\n{REPORTER}"
    (folder / "build_tester.py").write_text(content, encoding="utf-8")


def write_module(folder, name, where):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.py").write_text(f"WHERE = {where!r}\n", encoding="utf-8")


def load(root):
    return SubprocessFrontend(*SubprocessFrontend.create_args_from_folder(root)[:-1])


def report(frontend):
    return [requirement.name for requirement in frontend.get_requires_for_build_wheel().requires]


@pytest.mark.parametrize(
    "entry",
    [
        pytest.param(f"back{SEP}end", id="middle"),
        pytest.param(f"{SEP}backend", id="start"),
        pytest.param(f"backend{SEP}", id="end"),
        pytest.param(f"back{SEP}{SEP}end", id="consecutive"),
        pytest.param(f"a{SEP}b{SEP}c", id="several"),
        pytest.param(SEP, id="only"),
        pytest.param(f"outer/in{SEP}ner", id="last-component"),
        pytest.param(f"ou{SEP}ter/inner", id="parent-component"),
        pytest.param(f"ou{SEP}ter/in{SEP}ner", id="both-components"),
        pytest.param(f"back {SEP} end", id="with-spaces"),
    ],
)
def test_s1_separator_position(tmp_path, entry):
    root = tmp_path / "project"
    write_project(root, [entry])
    write_reporter(root / entry)
    assert report(load(root)) == ["real"]


@pytest.mark.parametrize("entry", [".", "backend", f"back{SEP}end"], ids=["root", "plain", "separator"])
def test_s1_separator_in_project_location(tmp_path, entry):
    root = tmp_path / f"check{SEP}out" / "project"
    write_project(root, [entry])
    write_reporter(root / entry)
    assert report(load(root)) == ["real"]


@pytest.fixture
def hooks_frontend(tmp_path):
    root = tmp_path / "project"
    entry = f"back{SEP}end"
    write_project(root, [entry])
    (root / entry).mkdir()
    (root / entry / "build_tester.py").write_text(HOOKS, encoding="utf-8")
    return load(root)


def test_s1_hook_requires_for_sdist(hooks_frontend):
    result = hooks_frontend.get_requires_for_build_sdist()
    assert [requirement.name for requirement in result.requires] == ["for-sdist"]


def test_s1_hook_prepare_metadata(hooks_frontend, tmp_path):
    result = hooks_frontend.prepare_metadata_for_build_wheel(tmp_path / "meta")
    assert result.metadata.name == "demo-1.0.dist-info"


def test_s1_hook_build_wheel(hooks_frontend, tmp_path):
    result = hooks_frontend.build_wheel(tmp_path / "wheels")
    assert result.wheel.name == "demo-1.0-py3-none-any.whl"


def test_s1_hook_build_sdist(hooks_frontend, tmp_path):
    result = hooks_frontend.build_sdist(tmp_path / "sdists")
    assert result.sdist.name == "demo-1.0.tar.gz"


def test_s1_repeated_calls(hooks_frontend):
    assert report(hooks_frontend) == ["for-wheel"]
    assert report(hooks_frontend) == ["for-wheel"]


def test_s1_relative_project_folder(tmp_path, monkeypatch):
    root = tmp_path / "project"
    entry = f"back{SEP}end"
    write_project(root, [entry])
    write_reporter(root / entry)
    monkeypatch.chdir(tmp_path)
    assert report(load(Path("project"))) == ["real"]


def test_s1_paths_given_to_constructor(tmp_path):
    first, second = tmp_path / f"fir{SEP}st", tmp_path / f"sec{SEP}ond"
    write_reporter(first, names=["helper_mod"])
    write_module(second, "helper_mod", "second")
    frontend = SubprocessFrontend(tmp_path, (first, second), "build_tester", None, ())
    assert report(frontend) == ["real", "second"]


def test_s1_backend_object_in_package(tmp_path):
    entry = f"back{SEP}end"
    write_project(tmp_path, [entry], backend="tester_pkg.inner:api")
    package = tmp_path / entry / "tester_pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "inner.py").write_text(
        "class Api:\n"
        "    def get_requires_for_build_wheel(self, config_settings=None):\n"
        "        return ['from-object']\n"
        "\n"
        "api = Api()\n",
        encoding="utf-8",
    )
    assert report(load(tmp_path)) == ["from-object"]


PAIRS = pytest.mark.parametrize(
    ("first", "second"),
    [
        pytest.param(f"on{SEP}e", "two", id="separator-first"),
        pytest.param("one", f"tw{SEP}o", id="separator-second"),
        pytest.param(f"on{SEP}e", f"tw{SEP}o", id="separator-both"),
    ],
)


@PAIRS
def test_s2_first_listed_wins_and_all_importable(tmp_path, first, second):
    write_project(tmp_path, [first, second])
    names = ["shared_mod", "only_first", "only_second"]
    write_reporter(tmp_path / first, "first", names)
    write_reporter(tmp_path / second, "second", names)
    write_module(tmp_path / first, "shared_mod", "shared-first")
    write_module(tmp_path / second, "shared_mod", "shared-second")
    write_module(tmp_path / first, "only_first", "a")
    write_module(tmp_path / second, "only_second", "b")
    assert report(load(tmp_path)) == ["first", "shared-first", "a", "b"]


@PAIRS
def test_s2_ahead_of_caller_python_path(tmp_path, monkeypatch, first, second):
    root = tmp_path / "project"
    outside = tmp_path / "outside"
    write_project(root, [first, second])
    write_reporter(root / first, names=["helper_mod"])
    write_module(root / second, "helper_mod", "in-tree")
    write_reporter(outside, "outside")
    write_module(outside, "helper_mod", "outside")
    monkeypatch.setenv("PYTHONPATH", str(outside))
    assert report(load(root)) == ["real", "in-tree"]


def test_s2_ahead_of_installed_packages(tmp_path):
    entry = f"back{SEP}end"
    write_project(tmp_path, [entry])
    write_reporter(tmp_path / entry, names=["packaging"])
    write_module(tmp_path / entry, "packaging", "in-tree")
    assert report(load(tmp_path)) == ["real", "in-tree"]


def test_s3_name_parts_are_not_searched(tmp_path):
    entry = f"left{SEP}right"
    write_project(tmp_path, [entry])
    write_reporter(tmp_path / entry, names=["left_mod", "right_mod"])
    for part in ("left", "right"):
        write_reporter(tmp_path / part, "decoy")
        write_module(tmp_path / part, f"{part}_mod", "decoy")
    assert report(load(tmp_path)) == ["real", "missing", "missing"]


@pytest.mark.parametrize(
    "entry",
    ["backend", f"back{SEP}end", f"{SEP}backend", f"backend{SEP}", f"back{SEP}{SEP}end"],
    ids=["plain", "middle", "start", "end", "consecutive"],
)
def test_s3_project_folder_not_importable_unless_listed(tmp_path, entry):
    write_project(tmp_path, [entry])
    write_reporter(tmp_path / entry, names=["stray_mod"])
    write_module(tmp_path, "stray_mod", "project-folder")
    assert report(load(tmp_path)) == ["real", "missing"]


def test_s3_project_folder_importable_when_listed(tmp_path):
    entry = f"back{SEP}end"
    write_project(tmp_path, [entry, "."])
    write_reporter(tmp_path / entry, names=["stray_mod"])
    write_module(tmp_path, "stray_mod", "project-folder")
    assert report(load(tmp_path)) == ["real", "project-folder"]


@pytest.mark.parametrize("entry", ["backend", f"back{SEP}end"], ids=["plain", "separator"])
def test_s4_caller_python_path_entries_importable_in_order(tmp_path, monkeypatch, entry):
    root = tmp_path / "project"
    one, two = tmp_path / "one", tmp_path / "two"
    write_project(root, [entry])
    write_reporter(root / entry, names=["shared_mod", "only_one", "only_two"])
    write_module(one, "shared_mod", "shared-one")
    write_module(two, "shared_mod", "shared-two")
    write_module(one, "only_one", "a")
    write_module(two, "only_two", "b")
    monkeypatch.setenv("PYTHONPATH", SEP.join([str(one), str(two)]))
    assert report(load(root)) == ["real", "shared-one", "a", "b"]


def test_s4_caller_python_path_without_backend_path(tmp_path, monkeypatch):
    root = tmp_path / "project"
    one, two = tmp_path / "one", tmp_path / "two"
    write_project(root, None)
    write_reporter(one, names=["helper_mod"])
    write_module(two, "helper_mod", "two")
    monkeypatch.setenv("PYTHONPATH", SEP.join([str(one), str(two)]))
    assert report(load(root)) == ["real", "two"]


@pytest.mark.parametrize("preset", [True, False], ids=["set", "unset"])
def test_s4_caller_state_unchanged(tmp_path, monkeypatch, preset):
    root = tmp_path / "project"
    entry = f"back{SEP}end"
    write_project(root, [entry])
    write_reporter(root / entry)
    if preset:
        monkeypatch.setenv("PYTHONPATH", str(tmp_path / "outside"))
    environ, path = dict(os.environ), list(sys.path)
    assert report(load(root)) == ["real"]
    # pytest itself updates this variable while a test runs
    ignored = "PYTEST_CURRENT_TEST"
    assert {k: v for k, v in os.environ.items() if k != ignored} == {k: v for k, v in environ.items() if k != ignored}
    assert sys.path == path


@pytest.mark.parametrize("entry", ["backend", "nested/backend", "with space", "."])
def test_s5_ordinary_names(tmp_path, entry):
    write_project(tmp_path, [entry])
    write_reporter(tmp_path / entry)
    assert report(load(tmp_path)) == ["real"]


def test_s5_no_backend_path_keeps_project_folder_out(tmp_path, monkeypatch):
    root = tmp_path / "project"
    outside = tmp_path / "outside"
    write_project(root, None)
    write_reporter(outside, names=["stray_mod"])
    write_module(root, "stray_mod", "project-folder")
    monkeypatch.setenv("PYTHONPATH", str(outside))
    assert report(load(root)) == ["real", "missing"]
