from __future__ import annotations

import hashlib
import importlib.metadata

import pytest
import tomlkit

from cleo.io.null_io import NullIO
from poetry.core.packages.package import Package
from poetry.factory import Factory
from poetry.repositories import Repository
from poetry.repositories import RepositoryPool


_real_version = importlib.metadata.version


def _version(name):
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

FILES = [
    "foo-1.0-py2-none-any.whl",
    "foo-1.0.tar.gz",
    "foo-1.0-py3-none-any.whl",
    "foo-1.0.zip",
    "foo-1.0-cp312-cp312-win_amd64.whl",
]


def digest(name):
    return hashlib.sha256(name.encode()).hexdigest()


def test_s2_second_source_distribution_not_in_wheels(tmp_path, monkeypatch):
    monkeypatch.setenv("POETRY_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(
        Exporter, "_get_poetry_version", lambda self: "2.3.0", raising=False
    )
    lines = [
        "[[package]]",
        'name = "foo"',
        'version = "1.0"',
        'description = ""',
        "optional = false",
        'python-versions = "*"',
        'groups = ["main"]',
        "files = [",
    ]
    for name in FILES:
        lines.append(f'    {{file = "{name}", hash = "sha256:{digest(name)}"}},')
    lines += [
        "]",
        "",
        "[metadata]",
        'lock-version = "2.1"',
        'python-versions = "*"',
        'content-hash = "123456789"',
        "",
    ]
    (tmp_path / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
    (tmp_path / "poetry.lock").write_text("\n".join(lines), encoding="utf-8")

    package = Package("foo", "1.0")
    package.files = [
        {
            "file": name,
            "hash": f"sha256:{digest(name)}",
            "url": f"https://example.org/files/{name}",
        }
        for name in FILES
    ]
    repository = Repository("PyPI")
    repository.add_package(package)
    pool = RepositoryPool()
    pool.add_repository(repository)
    poetry = Factory().create_poetry(tmp_path, disable_cache=True)
    poetry.set_pool(pool)

    Exporter(poetry, NullIO()).export("pylock.toml", tmp_path, "pylock.toml")

    content = (tmp_path / "pylock.toml").read_text(encoding="utf-8")
    exported = tomlkit.parse(content).unwrap()["packages"][0]
    names = [wheel["name"] for wheel in exported["wheels"]]
    assert not any(name.endswith((".tar.gz", ".zip")) for name in names)
    assert names == [name for name in FILES if name.endswith(".whl")]
