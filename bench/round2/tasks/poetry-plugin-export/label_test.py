from __future__ import annotations

import hashlib
import importlib.metadata
import json
import re

from datetime import datetime
from datetime import timezone

import pytest
import tomlkit

from cleo.io.null_io import NullIO
from poetry.core.packages.package import Package
from poetry.factory import Factory
from poetry.repositories import Repository
from poetry.repositories import RepositoryPool


_real_version = importlib.metadata.version


def _version(name):
    # The plugin may be run from a source tree without installed metadata.
    if name == "poetry-plugin-export":
        return "1.10.1"
    return _real_version(name)


with pytest.MonkeyPatch.context() as _patch:
    _patch.setattr(importlib.metadata, "version", _version)
    from poetry_plugin_export.exporter import Exporter


PYPROJECT = """\
[tool.poetry]
name = "root"
version = "1.0"
description = ""
authors = []

[tool.poetry.dependencies]
python = "*"
"""

METADATA = """
[metadata]
lock-version = "2.1"
python-versions = "*"
content-hash = "123456789"
"""

PYPI_INDEX = "https://pypi.org/simple"
OTHER_INDEX = "https://internal.example.org/simple"
WHEELS = [f"foo-1.0-cp3{minor}-none-any.whl" for minor in range(5)]
SDIST = "foo-1.0.tar.gz"


def digest(name):
    return hashlib.sha256(name.encode()).hexdigest()


def file_url(name):
    return f"https://example.org/files/{name}"


def entry(name):
    return {
        "name": name,
        "url": file_url(name),
        "hashes": {"sha256": digest(name)},
    }


def spec(name, files, source=None, extra=None):
    return {"name": name, "files": files, "source": source, "extra": extra or {}}


def lock_text(specs):
    lines = []
    for item in specs:
        lines += [
            "[[package]]",
            f"name = {json.dumps(item['name'])}",
            'version = "1.0"',
            'description = ""',
            "optional = false",
            'python-versions = "*"',
            'groups = ["main"]',
            "files = [",
        ]
        for name in item["files"]:
            lines.append(
                f'    {{file = "{name}", hash = "sha256:{digest(name)}"}},'
            )
        lines += ["]", ""]
        if item["source"]:
            lines.append("[package.source]")
            for key, value in item["source"].items():
                lines.append(f"{key} = {json.dumps(value)}")
            lines.append("")
    return "\n".join(lines) + METADATA


@pytest.fixture
def export(tmp_path, monkeypatch):
    monkeypatch.setenv("POETRY_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(
        Exporter, "_get_poetry_version", lambda self: "2.3.0", raising=False
    )

    def run(*specs, fmt="pylock.toml"):
        (tmp_path / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
        (tmp_path / "poetry.lock").write_text(lock_text(specs), encoding="utf-8")
        repositories = {
            "PyPI": Repository("PyPI"),
            "internal": Repository("internal"),
        }
        for item in specs:
            source = item["source"] or {}
            if source.get("type") == "url":
                continue
            package = Package(item["name"], "1.0")
            package.files = [
                {
                    "file": name,
                    "hash": f"sha256:{digest(name)}",
                    "url": file_url(name),
                    **item["extra"].get(name, {}),
                }
                for name in item["files"]
            ]
            repositories[source.get("reference", "PyPI")].add_package(package)
        pool = RepositoryPool()
        for repository in repositories.values():
            pool.add_repository(repository)
        poetry = Factory().create_poetry(tmp_path, disable_cache=True)
        poetry.set_pool(pool)
        Exporter(poetry, NullIO()).export(fmt, tmp_path, "exported.txt")
        content = (tmp_path / "exported.txt").read_text(encoding="utf-8")
        if fmt != "pylock.toml":
            return content
        packages = tomlkit.parse(content).unwrap()["packages"]
        return {package["name"]: package for package in packages}

    return run


def names(package):
    return [wheel["name"] for wheel in package["wheels"]]


def with_sdist(position, wheels=WHEELS, sdist=SDIST):
    return [*wheels[:position], sdist, *wheels[position:]]


@pytest.mark.parametrize("position", range(6))
def test_s1_all_wheels_for_every_sdist_position(export, position):
    package = export(spec("foo", with_sdist(position)))["foo"]
    assert sorted(names(package)) == sorted(WHEELS)


@pytest.mark.parametrize("count", [2, 3, 40])
def test_s1_all_wheels_for_different_counts(export, count):
    wheels = [f"foo-1.0-{i:03}-py3-none-any.whl" for i in range(count)]
    package = export(spec("foo", with_sdist(1, wheels)))["foo"]
    assert sorted(names(package)) == wheels


def test_s1_differently_normalized_names(export):
    files = [
        "foo.bar-1.0-py2-none-any.whl",
        "foo.bar-1.0.tar.gz",
        "foo_bar-1.0-py3-none-any.whl",
    ]
    package = export(spec("foo.bar", files))["foo-bar"]
    assert sorted(names(package)) == [files[0], files[2]]


@pytest.mark.parametrize("sdist", ["foo-1.0.tar.gz", "foo-1.0.zip"])
@pytest.mark.parametrize("position", [0, 2, 5])
def test_s2_sdist_exported_and_not_in_wheels(export, position, sdist):
    package = export(spec("foo", with_sdist(position, sdist=sdist)))["foo"]
    assert package["sdist"] == entry(sdist)
    assert sdist not in names(package)
    assert len(package["wheels"]) == len(WHEELS)


@pytest.mark.parametrize("position", [1, 3, 4])
def test_s3_wheels_keep_lock_order(export, position):
    package = export(spec("foo", with_sdist(position)))["foo"]
    assert names(package) == WHEELS


@pytest.mark.parametrize("position", [0, 2, 5])
def test_s3_lock_order_is_kept_when_not_alphabetical(export, position):
    wheels = [WHEELS[i] for i in (3, 0, 4, 1, 2)]
    package = export(spec("foo", with_sdist(position, wheels)))["foo"]
    assert names(package) == wheels


def test_s4_entries_carry_name_url_and_hash(export):
    package = export(spec("foo", with_sdist(2)))["foo"]
    assert package["sdist"] == entry(SDIST)
    assert package["wheels"] == [entry(name) for name in WHEELS]


def test_s4_entries_carry_their_own_size_and_upload_time(export):
    files = with_sdist(2)
    extra = {
        name: {"size": 100 + i, "upload_time": f"2024-01-0{i + 1}T03:04:05Z"}
        for i, name in enumerate(files)
    }
    expected = {
        name: {
            **entry(name),
            "size": 100 + i,
            "upload-time": datetime(2024, 1, i + 1, 3, 4, 5, tzinfo=timezone.utc),
        }
        for i, name in enumerate(files)
    }
    package = export(spec("foo", files, extra=extra))["foo"]
    assert package["sdist"] == expected[SDIST]
    assert package["wheels"] == [expected[name] for name in WHEELS]


@pytest.mark.parametrize("count", [1, 3])
def test_s5_only_wheels(export, count):
    package = export(spec("foo", WHEELS[:count]))["foo"]
    assert package == {
        "name": "foo",
        "version": "1.0",
        "index": PYPI_INDEX,
        "wheels": [entry(name) for name in WHEELS[:count]],
    }


@pytest.mark.parametrize("sdist", ["foo-1.0.tar.gz", "foo-1.0.zip"])
def test_s5_only_sdist(export, sdist):
    package = export(spec("foo", [sdist]))["foo"]
    assert package == {
        "name": "foo",
        "version": "1.0",
        "index": PYPI_INDEX,
        "sdist": entry(sdist),
    }


@pytest.mark.parametrize("position", [0, 5])
def test_s5_contiguous_wheels_with_sdist(export, position):
    package = export(spec("foo", with_sdist(position)))["foo"]
    assert package == {
        "name": "foo",
        "version": "1.0",
        "index": PYPI_INDEX,
        "sdist": entry(SDIST),
        "wheels": [entry(name) for name in WHEELS],
    }


def test_s6_other_configured_source(export):
    source = {"type": "legacy", "url": OTHER_INDEX, "reference": "internal"}
    package = export(spec("foo", with_sdist(2), source=source))["foo"]
    assert package["index"] == OTHER_INDEX
    assert package["sdist"] == entry(SDIST)
    assert package["wheels"] == [entry(name) for name in WHEELS]


def test_s6_every_package_in_the_lock_file(export):
    bar_wheels = ["bar-1.0-py2-none-any.whl", "bar-1.0-py3-none-any.whl"]
    packages = export(
        spec("bar", with_sdist(1, bar_wheels, "bar-1.0.zip")),
        spec("baz", ["baz-1.0-py3-none-any.whl"]),
        spec("foo", with_sdist(3)),
        spec("qux", ["qux-1.0.tar.gz"]),
    )
    assert set(packages) == {"bar", "baz", "foo", "qux"}
    assert packages["bar"]["sdist"] == entry("bar-1.0.zip")
    assert packages["bar"]["wheels"] == [entry(name) for name in bar_wheels]
    assert "sdist" not in packages["baz"]
    assert packages["baz"]["wheels"] == [entry("baz-1.0-py3-none-any.whl")]
    assert packages["foo"]["sdist"] == entry(SDIST)
    assert packages["foo"]["wheels"] == [entry(name) for name in WHEELS]
    assert packages["qux"]["sdist"] == entry("qux-1.0.tar.gz")
    assert "wheels" not in packages["qux"]


@pytest.mark.parametrize("name", ["foo-1.0.tar.gz", "foo-1.0-py3-none-any.whl"])
def test_s6_direct_url_keeps_single_archive(export, name):
    source = {"type": "url", "url": file_url(name)}
    package = export(spec("foo", [name], source=source))["foo"]
    assert package["archive"] == {
        "url": file_url(name),
        "hashes": {"sha256": digest(name)},
    }
    assert "sdist" not in package
    assert "wheels" not in package


def test_s6_requirements_txt_lists_all_hashes(export):
    files = with_sdist(2)
    content = export(spec("foo", files), fmt="requirements.txt")
    assert content.startswith("foo==1.0")
    hashes = re.findall(r"--hash=sha256:([0-9a-f]+)", content)
    assert sorted(hashes) == sorted(digest(name) for name in files)
