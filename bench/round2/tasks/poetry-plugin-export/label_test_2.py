from __future__ import annotations

import hashlib
import importlib.metadata

from datetime import datetime

import pytest
import tomlkit

from cleo.io.null_io import NullIO
from packaging.utils import canonicalize_name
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


PYPROJECT = """[tool.poetry]
name = "root"
version = "1.0"
description = ""
authors = []

[tool.poetry.dependencies]
python = "*"
"""

LEGACY = {"type": "legacy", "url": "https://foo.example/simple", "reference": "foo"}

TAGS = [
    "py2-none-any",
    "py3-none-any",
    "cp312-cp312-manylinux_2_17_x86_64",
    "cp311-cp311-win_amd64",
    "cp310-cp310-macosx_11_0_arm64",
]


def F(file, hash_=None, size=None, upload_time=None):
    if hash_ is None:
        hash_ = "sha256:" + hashlib.sha256(file.encode()).hexdigest()
    entry = {"file": file, "hash": hash_}
    if size is not None:
        entry["size"] = size
    if upload_time is not None:
        entry["upload_time"] = upload_time
    return entry


def P(name, files, repo="PyPI", source=None, locked=True, version="1.0"):
    return {
        "name": name,
        "version": version,
        "files": files,
        "repo": repo,
        "source": source,
        "locked": locked,
    }


def _wheels(name, count):
    return [F(name + "-1.0-" + TAGS[i] + ".whl") for i in range(count)]


def _url(repo, file):
    return "https://" + repo.lower() + ".example/files/" + file


def _lock_text(specs):
    parts = []
    for spec in specs:
        if not spec["locked"]:
            continue
        lines = [
            "[[package]]",
            'name = "' + spec["name"] + '"',
            'version = "' + spec["version"] + '"',
            'description = ""',
            "optional = false",
            'python-versions = "*"',
            'groups = ["main"]',
            "files = [",
        ]
        for f in spec["files"]:
            lines.append(
                '    {file = "' + f["file"] + '", hash = "' + f["hash"] + '"},'
            )
        lines.append("]")
        if spec["source"]:
            lines.append("")
            lines.append("[package.source]")
            for key, value in spec["source"].items():
                lines.append(key + ' = "' + value + '"')
        parts.append("\n".join(lines))
    parts.append(
        '[metadata]\nlock-version = "2.1"\npython-versions = "*"\n'
        'content-hash = "123456789"'
    )
    return "\n\n".join(parts) + "\n"


def _pool(specs):
    repos = {}
    for spec in specs:
        if spec["repo"] is None:
            continue
        repo = repos.get(spec["repo"])
        if repo is None:
            repo = repos[spec["repo"]] = Repository(spec["repo"])
        package = Package(spec["name"], spec["version"])
        files = []
        for f in spec["files"]:
            info = {
                "file": f["file"],
                "hash": f["hash"],
                "url": _url(spec["repo"], f["file"]),
            }
            if "size" in f:
                info["size"] = f["size"]
            if "upload_time" in f:
                info["upload_time"] = f["upload_time"]
            files.append(info)
        package.files = files
        repo.add_package(package)
    pool = RepositoryPool()
    for repo in repos.values():
        pool.add_repository(repo)
    return pool


def _export(tmp_path, monkeypatch, specs, fmt="pylock.toml"):
    monkeypatch.setenv("POETRY_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(
        Exporter, "_get_poetry_version", lambda self: "2.3.0", raising=False
    )
    project = tmp_path / "project"
    project.mkdir()
    (project / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
    (project / "poetry.lock").write_text(_lock_text(specs), encoding="utf-8")
    poetry = Factory().create_poetry(project, disable_cache=True)
    poetry.set_pool(_pool(specs))
    Exporter(poetry, NullIO()).export(fmt, project, fmt)
    return (project / fmt).read_text(encoding="utf-8")


def _pylock(tmp_path, monkeypatch, specs):
    content = _export(tmp_path, monkeypatch, specs)
    result = {}
    for pkg in tomlkit.parse(content).unwrap()["packages"]:
        assert pkg["name"] not in result
        result[pkg["name"]] = pkg
    return result


def _get(exported, name):
    return exported[canonicalize_name(name)]


def _check_entry(entry, f, repo):
    assert entry["name"] == f["file"]
    assert entry["url"] == _url(repo, f["file"])
    algorithm, value = f["hash"].split(":", 1)
    assert entry["hashes"] == {algorithm: value}
    if "size" in f:
        assert entry["size"] == f["size"]
    else:
        assert "size" not in entry
    if "upload_time" in f:
        expected = datetime.fromisoformat(f["upload_time"].replace("Z", "+00:00"))
        assert entry["upload-time"] == expected
    else:
        assert "upload-time" not in entry


def _check_package(exported, spec):
    pkg = _get(exported, spec["name"])
    wheels = [f for f in spec["files"] if f["file"].endswith(".whl")]
    sdists = [f for f in spec["files"] if f["file"].endswith((".tar.gz", ".zip"))]
    if wheels:
        assert [w["name"] for w in pkg["wheels"]] == [w["file"] for w in wheels]
        for entry, f in zip(pkg["wheels"], wheels):
            _check_entry(entry, f, spec["repo"])
    else:
        assert "wheels" not in pkg
    if sdists:
        assert len(sdists) == 1
        _check_entry(pkg["sdist"], sdists[0], spec["repo"])
    else:
        assert "sdist" not in pkg
    return pkg


def test_s1_sdist_between_differently_normalized_wheels(tmp_path, monkeypatch):
    spec = P(
        "foo.bar",
        [
            F("foo.bar-1.0-py2-none-any.whl"),
            F("foo.bar-1.0.tar.gz"),
            F("foo_bar-1.0-py3-none-any.whl"),
        ],
    )
    pkg = _get(_pylock(tmp_path, monkeypatch, [spec]), "foo.bar")
    names = [w["name"] for w in pkg["wheels"]]
    assert len(names) == 2
    assert set(names) == {
        "foo.bar-1.0-py2-none-any.whl",
        "foo_bar-1.0-py3-none-any.whl",
    }


@pytest.mark.parametrize("position", [0, 1, 2, 3, 4])
def test_s1_every_wheel_once_for_any_sdist_position(tmp_path, monkeypatch, position):
    wheels = _wheels("alpha", 4)
    files = wheels[:position] + [F("alpha-1.0.tar.gz")] + wheels[position:]
    pkg = _get(_pylock(tmp_path, monkeypatch, [P("alpha", files)]), "alpha")
    names = [w["name"] for w in pkg["wheels"]]
    assert len(names) == 4
    assert set(names) == {w["file"] for w in wheels}


def test_s1_many_wheels_with_sdist_in_the_middle(tmp_path, monkeypatch):
    wheels = [
        F("gamma-1.0-cp3%d-cp3%d-linux_x86_64.whl" % (i, i)) for i in range(20, 8, -1)
    ]
    files = wheels[:5] + [F("gamma-1.0.tar.gz")] + wheels[5:]
    pkg = _get(_pylock(tmp_path, monkeypatch, [P("gamma", files)]), "gamma")
    names = [w["name"] for w in pkg["wheels"]]
    assert len(names) == 12
    assert set(names) == {w["file"] for w in wheels}


def test_s1_zip_sdist_between_two_wheels(tmp_path, monkeypatch):
    files = [
        F("delta-1.0-py3-none-any.whl"),
        F("delta-1.0.zip"),
        F("delta-1.0-py2-none-any.whl"),
    ]
    pkg = _get(_pylock(tmp_path, monkeypatch, [P("delta", files)]), "delta")
    names = [w["name"] for w in pkg["wheels"]]
    assert len(names) == 2
    assert set(names) == {"delta-1.0-py3-none-any.whl", "delta-1.0-py2-none-any.whl"}


@pytest.mark.parametrize("suffix", [".tar.gz", ".zip"])
@pytest.mark.parametrize("position", [0, 1, 2])
def test_s2_sdist_exported_wherever_it_sits(tmp_path, monkeypatch, position, suffix):
    wheels = _wheels("alpha", 2)
    sdist = F("alpha-1.0" + suffix)
    files = wheels[:position] + [sdist] + wheels[position:]
    pkg = _get(_pylock(tmp_path, monkeypatch, [P("alpha", files)]), "alpha")
    assert pkg["sdist"]["name"] == sdist["file"]
    assert len(pkg["wheels"]) == 2
    for wheel in pkg["wheels"]:
        assert not wheel["name"].endswith((".tar.gz", ".zip"))
        assert wheel["name"] != sdist["file"]


def test_s2_sdist_between_wheels_has_its_own_entry(tmp_path, monkeypatch):
    sdist = F("alpha-1.0.tar.gz", size=4321, upload_time="2024-05-06T07:08:09Z")
    files = [F("alpha-1.0-py2-none-any.whl"), sdist, F("alpha-1.0-py3-none-any.whl")]
    pkg = _get(_pylock(tmp_path, monkeypatch, [P("alpha", files)]), "alpha")
    _check_entry(pkg["sdist"], sdist, "PyPI")


def test_s3_wheel_order_follows_lock_file(tmp_path, monkeypatch):
    files = [
        F("alpha-1.0-cp312-cp312-manylinux_2_17_x86_64.whl"),
        F("alpha-1.0-py2-none-any.whl"),
        F("alpha-1.0.tar.gz"),
        F("alpha-1.0-cp310-cp310-macosx_11_0_arm64.whl"),
        F("alpha-1.0-py3-none-any.whl"),
    ]
    pkg = _get(_pylock(tmp_path, monkeypatch, [P("alpha", files)]), "alpha")
    assert [w["name"] for w in pkg["wheels"]] == [
        "alpha-1.0-cp312-cp312-manylinux_2_17_x86_64.whl",
        "alpha-1.0-py2-none-any.whl",
        "alpha-1.0-cp310-cp310-macosx_11_0_arm64.whl",
        "alpha-1.0-py3-none-any.whl",
    ]


@pytest.mark.parametrize("position", [1, 2, 3])
def test_s3_reversed_wheel_order_kept_around_sdist(tmp_path, monkeypatch, position):
    wheels = list(reversed(_wheels("beta", 4)))
    files = wheels[:position] + [F("beta-1.0.tar.gz")] + wheels[position:]
    pkg = _get(_pylock(tmp_path, monkeypatch, [P("beta", files)]), "beta")
    assert [w["name"] for w in pkg["wheels"]] == [w["file"] for w in wheels]


def test_s4_entries_carry_their_own_file_data(tmp_path, monkeypatch):
    files = [
        F("alpha-1.0-py2-none-any.whl", size=100, upload_time="2024-01-01T00:00:00Z"),
        F(
            "alpha-1.0.tar.gz",
            hash_="sha512:" + "ab" * 64,
            size=200,
            upload_time="2024-02-02T10:20:30Z",
        ),
        F("alpha-1.0-py3-none-any.whl", size=300, upload_time="2024-03-03T03:03:03Z"),
        F("alpha-1.0-cp311-cp311-win_amd64.whl", hash_="sha384:" + "cd" * 48),
    ]
    spec = P("alpha", files)
    _check_package(_pylock(tmp_path, monkeypatch, [spec]), spec)


def test_s4_missing_metadata_not_borrowed_from_other_files(tmp_path, monkeypatch):
    files = [
        F("alpha-1.0-py2-none-any.whl", size=111, upload_time="2023-01-01T01:01:01Z"),
        F("alpha-1.0.tar.gz"),
        F("alpha-1.0-py3-none-any.whl"),
        F("alpha-1.0-cp312-cp312-manylinux_2_17_x86_64.whl", size=333),
    ]
    spec = P("alpha", files)
    _check_package(_pylock(tmp_path, monkeypatch, [spec]), spec)


def test_s4_entries_for_sdist_first_after_wheel_gap(tmp_path, monkeypatch):
    files = [
        F("alpha-1.0.zip", size=10, upload_time="2022-12-12T12:12:12Z"),
        F("alpha-1.0-py2-none-any.whl", size=20),
        F("alpha-1.0-py3-none-any.whl", upload_time="2022-11-11T11:11:11Z"),
    ]
    spec = P("alpha", files)
    _check_package(_pylock(tmp_path, monkeypatch, [spec]), spec)


def test_s5_sdist_before_contiguous_wheels(tmp_path, monkeypatch):
    files = [F("alpha-1.0.tar.gz", size=5, upload_time="2024-01-01T00:00:00Z")]
    files += [F(w["file"], size=7) for w in _wheels("alpha", 3)]
    spec = P("alpha", files)
    _check_package(_pylock(tmp_path, monkeypatch, [spec]), spec)


def test_s5_sdist_after_contiguous_wheels(tmp_path, monkeypatch):
    files = _wheels("alpha", 3) + [F("alpha-1.0.tar.gz", size=9)]
    spec = P("alpha", files)
    _check_package(_pylock(tmp_path, monkeypatch, [spec]), spec)


def test_s5_wheel_only_package_has_no_sdist(tmp_path, monkeypatch):
    spec = P("alpha", _wheels("alpha", 3))
    pkg = _check_package(_pylock(tmp_path, monkeypatch, [spec]), spec)
    assert "sdist" not in pkg


def test_s5_single_wheel_package(tmp_path, monkeypatch):
    spec = P("alpha", [F("alpha-1.0-py3-none-any.whl", size=42)])
    pkg = _check_package(_pylock(tmp_path, monkeypatch, [spec]), spec)
    assert "sdist" not in pkg
    assert len(pkg["wheels"]) == 1


@pytest.mark.parametrize("suffix", [".tar.gz", ".zip"])
def test_s5_sdist_only_package_has_no_wheels(tmp_path, monkeypatch, suffix):
    spec = P("alpha", [F("alpha-1.0" + suffix, size=77)])
    pkg = _check_package(_pylock(tmp_path, monkeypatch, [spec]), spec)
    assert "wheels" not in pkg


def test_s6_rule_holds_for_each_package(tmp_path, monkeypatch):
    specs = [
        P("alpha", [F("alpha-1.0-py2-none-any.whl"), F("alpha-1.0.tar.gz"), F("alpha-1.0-py3-none-any.whl")]),
        P("beta", _wheels("beta", 2)),
        P(
            "gamma",
            _wheels("gamma", 1) + [F("gamma-1.0.zip", size=3)] + _wheels("gamma", 5)[1:],
        ),
        P("delta", [F("delta-1.0.tar.gz")] + _wheels("delta", 2)),
        P("epsilon", [F("epsilon-1.0.tar.gz")]),
    ]
    exported = _pylock(tmp_path, monkeypatch, specs)
    assert len(exported) == 5
    for spec in specs:
        _check_package(exported, spec)


def test_s6_other_source_with_sdist_between_wheels(tmp_path, monkeypatch):
    files = [
        F("alpha-1.0-py2-none-any.whl", size=1),
        F("alpha-1.0.tar.gz", size=2),
        F("alpha-1.0-py3-none-any.whl", size=3),
    ]
    decoy_files = [F(f["file"], hash_="sha256:" + "0" * 64, size=999) for f in files]
    spec = P("alpha", files, repo="foo", source=LEGACY)
    decoy = P("alpha", decoy_files, repo="PyPI", locked=False)
    exported = _pylock(tmp_path, monkeypatch, [spec, decoy])
    pkg = _check_package(exported, spec)
    assert pkg["index"] == LEGACY["url"]


def test_s6_pypi_and_other_source_together(tmp_path, monkeypatch):
    specs = [
        P("alpha", [F("alpha-1.0-py2-none-any.whl"), F("alpha-1.0.tar.gz"), F("alpha-1.0-py3-none-any.whl")]),
        P(
            "beta",
            _wheels("beta", 2) + [F("beta-1.0.zip")] + _wheels("beta", 4)[2:],
            repo="foo",
            source=LEGACY,
        ),
    ]
    exported = _pylock(tmp_path, monkeypatch, specs)
    for spec in specs:
        _check_package(exported, spec)
    assert _get(exported, "alpha")["index"] == "https://pypi.org/simple"
    assert _get(exported, "beta")["index"] == LEGACY["url"]


def test_s6_direct_url_package_keeps_single_archive(tmp_path, monkeypatch):
    url = "https://example.org/direct-1.0.tar.gz"
    direct = P("direct", [F("direct-1.0.tar.gz")], repo=None, source={"type": "url", "url": url})
    indexed = P("alpha", [F("alpha-1.0-py2-none-any.whl"), F("alpha-1.0.tar.gz"), F("alpha-1.0-py3-none-any.whl")])
    exported = _pylock(tmp_path, monkeypatch, [direct, indexed])
    pkg = _get(exported, "direct")
    assert pkg["archive"]["url"] == url
    algorithm, value = direct["files"][0]["hash"].split(":", 1)
    assert pkg["archive"]["hashes"] == {algorithm: value}
    assert "sdist" not in pkg
    assert "wheels" not in pkg
    _check_package(exported, indexed)


def test_s6_requirements_txt_lists_all_hashes(tmp_path, monkeypatch):
    files = [
        F("alpha-1.0-py2-none-any.whl"),
        F("alpha-1.0.tar.gz"),
        F("alpha-1.0-py3-none-any.whl"),
        F("alpha-1.0-cp311-cp311-win_amd64.whl", hash_="sha512:" + "ef" * 64),
    ]
    content = _export(tmp_path, monkeypatch, [P("alpha", files)], fmt="requirements.txt")
    assert "alpha==1.0" in content
    for f in files:
        assert "--hash=" + f["hash"] in content


def test_s6_requirements_txt_lists_hashes_of_every_package(tmp_path, monkeypatch):
    specs = [
        P("alpha", [F("alpha-1.0-py2-none-any.whl"), F("alpha-1.0.tar.gz"), F("alpha-1.0-py3-none-any.whl")]),
        P("beta", [F("beta-1.0.zip")] + _wheels("beta", 2), repo="foo", source=LEGACY),
        P("gamma", _wheels("gamma", 3)),
    ]
    content = _export(tmp_path, monkeypatch, specs, fmt="requirements.txt")
    for spec in specs:
        assert spec["name"] + "==1.0" in content
        for f in spec["files"]:
            assert "--hash=" + f["hash"] in content
