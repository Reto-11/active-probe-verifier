from __future__ import annotations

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

LOCK = """\
[[package]]
name = "foo.bar"
version = "1.0"
description = ""
optional = false
python-versions = "*"
groups = ["main"]
files = [
    {file = "foo.bar-1.0-py2-none-any.whl", hash = "sha256:aaaa"},
    {file = "foo.bar-1.0.tar.gz", hash = "sha256:bbbb"},
    {file = "foo_bar-1.0-py3-none-any.whl", hash = "sha256:cccc"},
]

[metadata]
lock-version = "2.1"
python-versions = "*"
content-hash = "123456789"
"""


def test_sdist_between_wheels(tmp_path, monkeypatch):
    monkeypatch.setenv("POETRY_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(
        Exporter, "_get_poetry_version", lambda self: "2.3.0", raising=False
    )
    (tmp_path / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
    (tmp_path / "poetry.lock").write_text(LOCK, encoding="utf-8")

    package = Package("foo.bar", "1.0")
    package.files = [
        {"file": name, "hash": hash_, "url": f"https://example.org/{name}"}
        for name, hash_ in [
            ("foo.bar-1.0-py2-none-any.whl", "sha256:aaaa"),
            ("foo.bar-1.0.tar.gz", "sha256:bbbb"),
            ("foo_bar-1.0-py3-none-any.whl", "sha256:cccc"),
        ]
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
    assert exported["sdist"]["name"] == "foo.bar-1.0.tar.gz"
    assert {wheel["name"] for wheel in exported["wheels"]} == {
        "foo.bar-1.0-py2-none-any.whl",
        "foo_bar-1.0-py3-none-any.whl",
    }
