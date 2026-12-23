from __future__ import annotations

import hashlib
import importlib.metadata
import itertools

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

CUSTOM_URL = "https://custom.example.org/simple"


def hash_for(name):
    return "sha256:" + hashlib.sha256(name.encode()).hexdigest()


def url_for(name):
    return f"https://files.example.org/packages/{name}"


def size_for(name):
    return 1000 + sum(name.encode())


def time_for(name):
    day = 1 + sum(name.encode()) % 27
    return f"2024-03-{day:02d}T10:20:30Z"


def build_lock(packages):
    parts = []
    for pkg in packages:
        lines = [
            "[[package]]",
            f'name = "{pkg["name"]}"',
            f'version = "{pkg.get("version", "1.0")}"',
            'description = ""',
            "optional = false",
            'python-versions = "*"',
            'groups = ["main"]',
            "files = [",
        ]
        for f in pkg["files"]:
            lines.append(f'    {{file = "{f}", hash = "{hash_for(f)}"}},')
        lines.append("]")
        src = pkg.get("source")
        if src == "custom":
            lines += [
                "",
                "[package.source]",
                'type = "legacy"',
                f'url = "{CUSTOM_URL}"',
                'reference = "custom"',
            ]
        elif src == "url":
            lines += [
                "",
                "[package.source]",
                'type = "url"',
                f'url = "{pkg["direct_url"]}"',
            ]
        parts.append("\n".join(lines) + "\n")
    meta = (
        "[metadata]\n"
        'lock-version = "2.1"\n'
        'python-versions = "*"\n'
        'content-hash = "123456789"\n'
    )
    return "\n".join(parts) + "\n" + meta


def run_export(tmp_path, monkeypatch, packages, fmt="pylock.toml", repo_name="PyPI"):
    monkeypatch.setenv("POETRY_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(
        Exporter, "_get_poetry_version", lambda self: "2.3.0", raising=False
    )
    (tmp_path / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
    (tmp_path / "poetry.lock").write_text(build_lock(packages), encoding="utf-8")

    repository = Repository(repo_name)
    for pkg in packages:
        if pkg.get("source") == "url":
            continue
        p = Package(pkg["name"], pkg.get("version", "1.0"))
        p.files = [
            {
                "file": f,
                "hash": hash_for(f),
                "url": url_for(f),
                "size": size_for(f),
                "upload_time": time_for(f),
            }
            for f in pkg["files"]
        ]
        repository.add_package(p)
    pool = RepositoryPool()
    pool.add_repository(repository)
    poetry = Factory().create_poetry(tmp_path, disable_cache=True)
    poetry.set_pool(pool)

    Exporter(poetry, NullIO()).export(fmt, tmp_path, fmt)
    content = (tmp_path / fmt).read_text(encoding="utf-8")
    if fmt == "pylock.toml":
        return tomlkit.parse(content).unwrap()
    return content


def canon(name):
    return name.lower().replace(".", "-").replace("_", "-")


def find(doc, name):
    matches = [p for p in doc["packages"] if canon(p["name"]) == canon(name)]
    assert len(matches) == 1
    return matches[0]


def is_wheel(f):
    return f.endswith(".whl")


def check_entry(entry, fname):
    assert entry["name"] == fname
    assert entry["url"] == url_for(fname)
    algo, digest = hash_for(fname).split(":")
    assert entry["hashes"] == {algo: digest}
    assert entry["size"] == size_for(fname)
    expected_time = datetime.fromisoformat(time_for(fname).replace("Z", "+00:00"))
    got = entry["upload-time"]
    if got.tzinfo is None:
        got = got.replace(tzinfo=timezone.utc)
    assert got == expected_time


def check_package(entry, files):
    exp_wheels = [f for f in files if is_wheel(f)]
    exp_sdists = [f for f in files if not is_wheel(f)]
    got_wheels = entry.get("wheels", [])
    assert [w["name"] for w in got_wheels] == exp_wheels
    for w in got_wheels:
        check_entry(w, w["name"])
    if exp_sdists:
        assert entry["sdist"]["name"] == exp_sdists[0]
        check_entry(entry["sdist"], exp_sdists[0])
    else:
        assert "sdist" not in entry
    if not exp_wheels:
        assert "wheels" not in entry


def wheel_names(prefix, n, start=0):
    return [f"{prefix}-1.0-cp3{start + i}-none-any.whl" for i in range(n)]


def test_reported_case(tmp_path, monkeypatch):
    files = [
        "foo.bar-1.0-py2-none-any.whl",
        "foo.bar-1.0.tar.gz",
        "foo_bar-1.0-py3-none-any.whl",
    ]
    doc = run_export(tmp_path, monkeypatch, [{"name": "foo.bar", "files": files}])
    entry = find(doc, "foo.bar")
    assert [w["name"] for w in entry["wheels"]] == [
        "foo.bar-1.0-py2-none-any.whl",
        "foo_bar-1.0-py3-none-any.whl",
    ]
    assert entry["sdist"]["name"] == "foo.bar-1.0.tar.gz"
    check_package(entry, files)


def test_reported_case_hashes_exact(tmp_path, monkeypatch):
    files = [
        "foo.bar-1.0-py2-none-any.whl",
        "foo.bar-1.0.tar.gz",
        "foo_bar-1.0-py3-none-any.whl",
    ]
    doc = run_export(tmp_path, monkeypatch, [{"name": "foo.bar", "files": files}])
    entry = find(doc, "foo.bar")
    assert entry["wheels"][0]["hashes"] == {"sha256": hash_for(files[0])[7:]}
    assert entry["wheels"][1]["hashes"] == {"sha256": hash_for(files[2])[7:]}
    assert entry["sdist"]["hashes"] == {"sha256": hash_for(files[1])[7:]}


_PERM_FILES = [
    "pkg-1.0-py2-none-any.whl",
    "pkg-1.0.tar.gz",
    "pkg-1.0-py3-none-any.whl",
]


@pytest.mark.parametrize("order", list(itertools.permutations(_PERM_FILES)))
def test_all_permutations_of_three(tmp_path, monkeypatch, order):
    files = list(order)
    doc = run_export(tmp_path, monkeypatch, [{"name": "pkg", "files": files}])
    check_package(find(doc, "pkg"), files)


@pytest.mark.parametrize("pos", range(6))
def test_sdist_at_every_position_among_five_wheels(tmp_path, monkeypatch, pos):
    wheels = wheel_names("pkg", 5)
    files = wheels[:pos] + ["pkg-1.0.tar.gz"] + wheels[pos:]
    doc = run_export(tmp_path, monkeypatch, [{"name": "pkg", "files": files}])
    entry = find(doc, "pkg")
    check_package(entry, files)
    assert len(entry["wheels"]) == 5


@pytest.mark.parametrize("pos", [0, 1, 2, 3])
def test_zip_sdist_at_any_position(tmp_path, monkeypatch, pos):
    wheels = wheel_names("pkg", 3)
    files = wheels[:pos] + ["pkg-1.0.zip"] + wheels[pos:]
    doc = run_export(tmp_path, monkeypatch, [{"name": "pkg", "files": files}])
    entry = find(doc, "pkg")
    check_package(entry, files)
    assert entry["sdist"]["name"] == "pkg-1.0.zip"
    assert all(not w["name"].endswith(".zip") for w in entry["wheels"])


def test_sdist_never_in_wheels(tmp_path, monkeypatch):
    files = ["a-1.0-py2-none-any.whl", "a-1.0.tar.gz", "a-1.0-py3-none-any.whl"]
    doc = run_export(tmp_path, monkeypatch, [{"name": "a", "files": files}])
    entry = find(doc, "a")
    assert all(w["name"].endswith(".whl") for w in entry["wheels"])
    assert entry["sdist"]["name"] == "a-1.0.tar.gz"


def test_no_duplicate_wheels(tmp_path, monkeypatch):
    wheels = wheel_names("pkg", 8)
    files = wheels[:3] + ["pkg-1.0.tar.gz"] + wheels[3:]
    doc = run_export(tmp_path, monkeypatch, [{"name": "pkg", "files": files}])
    names = [w["name"] for w in find(doc, "pkg")["wheels"]]
    assert len(names) == len(set(names)) == 8


def test_wheel_order_preserved_non_sorted(tmp_path, monkeypatch):
    files = [
        "pkg-1.0-py9-none-any.whl",
        "pkg-1.0.tar.gz",
        "pkg-1.0-py1-none-any.whl",
        "pkg_1.0-py5-none-any.whl",
        "pkg-1.0-py3-none-any.whl",
    ]
    doc = run_export(tmp_path, monkeypatch, [{"name": "pkg", "files": files}])
    assert [w["name"] for w in find(doc, "pkg")["wheels"]] == [
        f for f in files if is_wheel(f)
    ]


def test_sdist_in_between_many_groups(tmp_path, monkeypatch):
    files = (
        wheel_names("pkg", 3)
        + ["pkg-1.0.tar.gz"]
        + wheel_names("pkg", 3, start=3)
    )
    doc = run_export(tmp_path, monkeypatch, [{"name": "pkg", "files": files}])
    check_package(find(doc, "pkg"), files)


def test_large_number_of_wheels(tmp_path, monkeypatch):
    wheels = wheel_names("big", 120)
    files = wheels[:40] + ["big-1.0.tar.gz"] + wheels[40:]
    doc = run_export(tmp_path, monkeypatch, [{"name": "big", "files": files}])
    entry = find(doc, "big")
    assert len(entry["wheels"]) == 120
    check_package(entry, files)


def test_large_number_of_wheels_sdist_last(tmp_path, monkeypatch):
    files = wheel_names("big", 60) + ["big-1.0.tar.gz"]
    doc = run_export(tmp_path, monkeypatch, [{"name": "big", "files": files}])
    check_package(find(doc, "big"), files)


def test_wheels_adjacent_unchanged_sdist_first(tmp_path, monkeypatch):
    files = ["pkg-1.0.tar.gz"] + wheel_names("pkg", 3)
    doc = run_export(tmp_path, monkeypatch, [{"name": "pkg", "files": files}])
    check_package(find(doc, "pkg"), files)


def test_wheels_adjacent_unchanged_sdist_last(tmp_path, monkeypatch):
    files = wheel_names("pkg", 3) + ["pkg-1.0.tar.gz"]
    doc = run_export(tmp_path, monkeypatch, [{"name": "pkg", "files": files}])
    check_package(find(doc, "pkg"), files)


def test_only_wheels_has_no_sdist_key(tmp_path, monkeypatch):
    files = wheel_names("pkg", 3)
    doc = run_export(tmp_path, monkeypatch, [{"name": "pkg", "files": files}])
    entry = find(doc, "pkg")
    assert "sdist" not in entry
    check_package(entry, files)


def test_single_wheel_only(tmp_path, monkeypatch):
    files = ["pkg-1.0-py3-none-any.whl"]
    doc = run_export(tmp_path, monkeypatch, [{"name": "pkg", "files": files}])
    entry = find(doc, "pkg")
    assert "sdist" not in entry
    assert len(entry["wheels"]) == 1
    check_package(entry, files)


def test_only_sdist_has_no_wheels_key(tmp_path, monkeypatch):
    files = ["pkg-1.0.tar.gz"]
    doc = run_export(tmp_path, monkeypatch, [{"name": "pkg", "files": files}])
    entry = find(doc, "pkg")
    assert "wheels" not in entry
    check_package(entry, files)


def test_only_zip_sdist(tmp_path, monkeypatch):
    files = ["pkg-1.0.zip"]
    doc = run_export(tmp_path, monkeypatch, [{"name": "pkg", "files": files}])
    entry = find(doc, "pkg")
    assert "wheels" not in entry
    assert entry["sdist"]["name"] == "pkg-1.0.zip"


def test_index_is_pypi_default(tmp_path, monkeypatch):
    files = ["pkg-1.0-py2-none-any.whl", "pkg-1.0.tar.gz", "pkg-1.0-py3-none-any.whl"]
    doc = run_export(tmp_path, monkeypatch, [{"name": "pkg", "files": files}])
    assert find(doc, "pkg")["index"] == "https://pypi.org/simple"


def test_custom_source_sdist_between_wheels(tmp_path, monkeypatch):
    files = ["pkg-1.0-py2-none-any.whl", "pkg-1.0.tar.gz", "pkg-1.0-py3-none-any.whl"]
    doc = run_export(
        tmp_path,
        monkeypatch,
        [{"name": "pkg", "files": files, "source": "custom"}],
        repo_name="custom",
    )
    entry = find(doc, "pkg")
    assert entry["index"] == CUSTOM_URL
    check_package(entry, files)


def test_custom_source_many_wheels(tmp_path, monkeypatch):
    wheels = wheel_names("pkg", 10)
    files = wheels[:4] + ["pkg-1.0.tar.gz"] + wheels[4:]
    doc = run_export(
        tmp_path,
        monkeypatch,
        [{"name": "pkg", "files": files, "source": "custom"}],
        repo_name="custom",
    )
    check_package(find(doc, "pkg"), files)


def test_multiple_packages_mixed_layouts(tmp_path, monkeypatch):
    specs = {
        "alpha": ["alpha-1.0-py2-none-any.whl", "alpha-1.0.tar.gz", "alpha-1.0-py3-none-any.whl"],
        "beta": wheel_names("beta", 3) + ["beta-1.0.tar.gz"],
        "gamma": ["gamma-1.0.tar.gz"] + wheel_names("gamma", 2),
        "delta": wheel_names("delta", 2),
        "epsilon": ["epsilon-1.0.tar.gz"],
        "zeta": wheel_names("zeta", 2) + ["zeta-1.0.zip"] + wheel_names("zeta", 2, 2),
    }
    packages = [{"name": n, "files": f} for n, f in specs.items()]
    doc = run_export(tmp_path, monkeypatch, packages)
    assert len(doc["packages"]) == len(specs)
    for name, files in specs.items():
        check_package(find(doc, name), files)


def test_multiple_packages_each_with_interleaved_sdist(tmp_path, monkeypatch):
    specs = {}
    for i in range(8):
        n = f"lib{i}"
        w = wheel_names(n, 4)
        specs[n] = w[: i % 5] + [f"{n}-1.0.tar.gz"] + w[i % 5 :]
    packages = [{"name": n, "files": f} for n, f in specs.items()]
    doc = run_export(tmp_path, monkeypatch, packages)
    for name, files in specs.items():
        check_package(find(doc, name), files)


def test_entries_use_own_file_data(tmp_path, monkeypatch):
    files = ["pkg-1.0-py2-none-any.whl", "pkg-1.0.tar.gz", "pkg-1.0-py3-none-any.whl"]
    doc = run_export(tmp_path, monkeypatch, [{"name": "pkg", "files": files}])
    entry = find(doc, "pkg")
    urls = [w["url"] for w in entry["wheels"]] + [entry["sdist"]["url"]]
    assert len(set(urls)) == 3
    hashes = [tuple(w["hashes"].items()) for w in entry["wheels"]]
    hashes.append(tuple(entry["sdist"]["hashes"].items()))
    assert len(set(hashes)) == 3


def test_package_metadata_unchanged(tmp_path, monkeypatch):
    files = ["pkg-1.0-py2-none-any.whl", "pkg-1.0.tar.gz", "pkg-1.0-py3-none-any.whl"]
    doc = run_export(tmp_path, monkeypatch, [{"name": "pkg", "files": files}])
    entry = find(doc, "pkg")
    assert entry["name"] == "pkg"
    assert entry["version"] == "1.0"
    assert doc["lock-version"] == "1.0"
    assert doc["created-by"] == "poetry-plugin-export"
    assert doc["tool"]["poetry-plugin-export"]["groups"] == ["main"]


def test_output_is_valid_toml_text(tmp_path, monkeypatch):
    files = ["pkg-1.0-py2-none-any.whl", "pkg-1.0.tar.gz", "pkg-1.0-py3-none-any.whl"]
    run_export(tmp_path, monkeypatch, [{"name": "pkg", "files": files}])
    text = (tmp_path / "pylock.toml").read_text(encoding="utf-8")
    parsed = tomlkit.parse(text).unwrap()
    assert "pkg-1.0-py2-none-any.whl" in text
    assert "pkg-1.0-py3-none-any.whl" in text
    assert parsed["packages"][0]["sdist"]["name"] == "pkg-1.0.tar.gz"


def test_direct_url_archive_unchanged(tmp_path, monkeypatch):
    fname = "dd-1.0-py3-none-any.whl"
    direct = f"https://example.org/{fname}"
    doc = run_export(
        tmp_path,
        monkeypatch,
        [
            {
                "name": "dd",
                "files": [fname],
                "source": "url",
                "direct_url": direct,
            }
        ],
    )
    entry = find(doc, "dd")
    assert entry["archive"]["url"] == direct
    assert entry["archive"]["hashes"] == {"sha256": hash_for(fname)[7:]}
    assert "wheels" not in entry
    assert "sdist" not in entry


def test_direct_url_alongside_index_package(tmp_path, monkeypatch):
    fname = "dd-1.0-py3-none-any.whl"
    direct = f"https://example.org/{fname}"
    idx_files = ["pkg-1.0-py2-none-any.whl", "pkg-1.0.tar.gz", "pkg-1.0-py3-none-any.whl"]
    doc = run_export(
        tmp_path,
        monkeypatch,
        [
            {"name": "dd", "files": [fname], "source": "url", "direct_url": direct},
            {"name": "pkg", "files": idx_files},
        ],
    )
    assert "archive" in find(doc, "dd")
    assert "wheels" not in find(doc, "dd")
    check_package(find(doc, "pkg"), idx_files)
    assert "archive" not in find(doc, "pkg")


def test_requirements_txt_lists_all_hashes(tmp_path, monkeypatch):
    files = ["pkg-1.0-py2-none-any.whl", "pkg-1.0.tar.gz", "pkg-1.0-py3-none-any.whl"]
    content = run_export(
        tmp_path,
        monkeypatch,
        [{"name": "pkg", "files": files}],
        fmt="requirements.txt",
    )
    for f in files:
        assert f"--hash={hash_for(f)}" in content
    assert "pkg==1.0" in content


def test_requirements_txt_many_files(tmp_path, monkeypatch):
    wheels = wheel_names("pkg", 6)
    files = wheels[:2] + ["pkg-1.0.tar.gz"] + wheels[2:]
    content = run_export(
        tmp_path,
        monkeypatch,
        [{"name": "pkg", "files": files}],
        fmt="requirements.txt",
    )
    for f in files:
        assert content.count(hash_for(f)) == 1


def test_missing_upload_time_and_size_omitted(tmp_path, monkeypatch):
    # Index data without size / upload_time must still export every wheel.
    monkeypatch.setenv("POETRY_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(
        Exporter, "_get_poetry_version", lambda self: "2.3.0", raising=False
    )
    files = ["pkg-1.0-py2-none-any.whl", "pkg-1.0.tar.gz", "pkg-1.0-py3-none-any.whl"]
    (tmp_path / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
    (tmp_path / "poetry.lock").write_text(
        build_lock([{"name": "pkg", "files": files}]), encoding="utf-8"
    )
    p = Package("pkg", "1.0")
    p.files = [{"file": f, "hash": hash_for(f), "url": url_for(f)} for f in files]
    repository = Repository("PyPI")
    repository.add_package(p)
    pool = RepositoryPool()
    pool.add_repository(repository)
    poetry = Factory().create_poetry(tmp_path, disable_cache=True)
    poetry.set_pool(pool)
    Exporter(poetry, NullIO()).export("pylock.toml", tmp_path, "pylock.toml")
    doc = tomlkit.parse((tmp_path / "pylock.toml").read_text("utf-8")).unwrap()
    entry = find(doc, "pkg")
    assert [w["name"] for w in entry["wheels"]] == [files[0], files[2]]
    assert entry["sdist"]["name"] == files[1]
    for e in [*entry["wheels"], entry["sdist"]]:
        assert "size" not in e
        assert "upload-time" not in e
        assert e["url"] == url_for(e["name"])
