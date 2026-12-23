import os
from pathlib import Path

import pytest

from cloakbrowser.download import clear_cache


@pytest.fixture
def cache(tmp_path, monkeypatch):
    d = tmp_path / "cache"
    d.mkdir()
    monkeypatch.setenv("CLOAKBROWSER_CACHE_DIR", str(d))
    return d


def make_build(cache, name="chromium-145.0.7632.159.7", files=("chrome",)):
    b = cache / name
    b.mkdir(parents=True)
    for f in files:
        p = b / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"bin")
    return b


def snapshot(root):
    out = {}
    for p in sorted(root.rglob("*")):
        rel = str(p.relative_to(root))
        if p.is_symlink():
            out[rel] = ("link", os.readlink(p))
        elif p.is_dir():
            out[rel] = ("dir",)
        else:
            out[rel] = ("file", p.read_bytes())
    return out


# ---- reported case ----

def test_issue_example(cache):
    b = make_build(cache)
    (cache / "license.key").write_text("cb_example")
    clear_cache()
    assert not b.exists()
    assert (cache / "license.key").read_text() == "cb_example"
    assert cache.is_dir()


def test_geoip_preserved(cache):
    make_build(cache)
    g = cache / "GeoLite2-City.mmdb"
    g.write_bytes(b"geo")
    clear_cache()
    assert g.read_bytes() == b"geo"


def test_geoip_directory_preserved(cache):
    make_build(cache)
    g = cache / "geoip"
    g.mkdir()
    (g / "GeoLite2-City.mmdb").write_bytes(b"geo")
    clear_cache()
    assert (g / "GeoLite2-City.mmdb").read_bytes() == b"geo"


# ---- builds removed ----

def test_single_build_removed(cache):
    b = make_build(cache)
    clear_cache()
    assert not b.exists()


def test_multiple_builds_removed(cache):
    bs = [make_build(cache, n) for n in ("chromium-1", "chromium-2.0", "chromium-145.0.7632.159.7")]
    clear_cache()
    assert all(not b.exists() for b in bs)


def test_build_with_nested_contents_removed(cache):
    b = make_build(cache, files=("chrome", "locales/en.pak", "a/b/c/d/e.txt", ".hidden"))
    clear_cache()
    assert not b.exists()


def test_empty_build_dir_removed(cache):
    b = cache / "chromium-empty"
    b.mkdir()
    clear_cache()
    assert not b.exists()


def test_incomplete_build_removed(cache):
    b = make_build(cache, "chromium-146", files=("partial.download",))
    clear_cache()
    assert not b.exists()


@pytest.mark.parametrize("name", [
    "chromium-",
    "chromium-abc",
    "chromium-145",
    "chromium-145.0.7632.159.7",
    "chromium-145.tmp",
    "chromium-145.partial",
    "chromium-x-y-z",
    "chromium-UPPER",
    "chromium-145 with space",
    "chromium--",
])
def test_prefix_variants_removed(cache, name):
    b = make_build(cache, name)
    clear_cache()
    assert not b.exists()


def test_read_only_file_inside_build(cache):
    b = make_build(cache, files=("ro",))
    os.chmod(b / "ro", 0o444)
    clear_cache()
    assert not b.exists()


def test_symlink_inside_build_does_not_delete_target(cache, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_text("keep")
    b = make_build(cache)
    try:
        os.symlink(outside, b / "link")
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unsupported")
    clear_cache()
    assert not b.exists()
    assert (outside / "keep.txt").read_text() == "keep"


# ---- things that must stay ----

def test_non_build_directories_kept(cache):
    make_build(cache)
    d = cache / "other"
    d.mkdir()
    (d / "f.txt").write_text("x")
    clear_cache()
    assert (d / "f.txt").read_text() == "x"


@pytest.mark.parametrize("name", [
    "Chromium-145",
    "CHROMIUM-145",
    "chromium",
    "chromium145",
    "chrome-145",
    "my-chromium-145",
    "_chromium-145",
    ".chromium-145",
    " chromium-145",
    "chromiumn-145",
    "chromium_145",
])
def test_similar_named_dirs_kept(cache, name):
    d = cache / name
    d.mkdir()
    (d / "f").write_text("x")
    make_build(cache)
    clear_cache()
    assert (d / "f").read_text() == "x"


def test_hidden_files_and_dirs_kept(cache):
    make_build(cache)
    (cache / ".hidden").write_text("h")
    hd = cache / ".hiddendir"
    hd.mkdir()
    (hd / "x").write_text("x")
    clear_cache()
    assert (cache / ".hidden").read_text() == "h"
    assert (hd / "x").read_text() == "x"


@pytest.mark.parametrize("name", [
    "chromium-145",
    "chromium-",
    "chromium-145.0.7632.159.7",
    "chromium-file.txt",
])
def test_regular_file_with_build_name_kept(cache, name):
    f = cache / name
    f.write_text("i am a file")
    clear_cache()
    assert f.is_file()
    assert f.read_text() == "i am a file"


def test_regular_file_named_like_build_does_not_block_clearing(cache):
    (cache / "chromium-aaa").write_text("file")
    b1 = make_build(cache, "chromium-bbb")
    b2 = make_build(cache, "chromium-zzz")
    clear_cache()
    assert not b1.exists()
    assert not b2.exists()
    assert (cache / "chromium-aaa").read_text() == "file"


def test_file_sorting_between_builds(cache):
    b1 = make_build(cache, "chromium-1")
    (cache / "chromium-2").write_text("f")
    b3 = make_build(cache, "chromium-3")
    clear_cache()
    assert not b1.exists() and not b3.exists()
    assert (cache / "chromium-2").read_text() == "f"


def test_deeper_chromium_dir_in_non_build_kept(cache):
    make_build(cache)
    nested = cache / "other" / "chromium-145"
    nested.mkdir(parents=True)
    (nested / "chrome").write_text("deep")
    clear_cache()
    assert (nested / "chrome").read_text() == "deep"


def test_chromium_dir_nested_in_file_named_dir_of_geoip(cache):
    make_build(cache)
    nested = cache / "geoip" / "chromium-1" / "x"
    nested.mkdir(parents=True)
    (nested / "f").write_text("v")
    clear_cache()
    assert (nested / "f").read_text() == "v"


def test_cache_dir_kept_when_empty_after(cache):
    make_build(cache)
    clear_cache()
    assert cache.is_dir()
    assert list(cache.iterdir()) == []


def test_everything_else_unchanged(cache):
    make_build(cache, "chromium-1")
    make_build(cache, "chromium-2")
    (cache / "license.key").write_text("cb_k")
    (cache / "chromium-file").write_text("f")
    (cache / ".state").write_text("s")
    (cache / "geoip").mkdir()
    (cache / "geoip" / "db.mmdb").write_bytes(b"\x00\x01")
    (cache / "geoip" / "sub").mkdir()
    (cache / "geoip" / "sub" / "x").write_text("x")
    (cache / "empty_dir").mkdir()
    before = snapshot(cache)
    expected = {k: v for k, v in before.items()
                if not (k.split(os.sep)[0] in ("chromium-1", "chromium-2"))}
    clear_cache()
    assert snapshot(cache) == expected


def test_symlink_to_dir_named_like_build_not_followed(cache, tmp_path):
    target = tmp_path / "target"
    target.mkdir()
    (target / "keep").write_text("k")
    try:
        os.symlink(target, cache / "chromium-link")
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unsupported")
    clear_cache()
    assert (target / "keep").read_text() == "k"


def test_symlink_named_other_kept(cache, tmp_path):
    target = tmp_path / "t"
    target.mkdir()
    (target / "k").write_text("k")
    try:
        os.symlink(target, cache / "link")
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unsupported")
    make_build(cache)
    clear_cache()
    assert os.path.islink(cache / "link")
    assert (target / "k").read_text() == "k"


# ---- no-op cases ----

def test_no_builds_noop(cache):
    (cache / "license.key").write_text("cb")
    d = cache / "geoip"
    d.mkdir()
    before = snapshot(cache)
    clear_cache()
    assert snapshot(cache) == before


def test_empty_cache_dir_noop(cache):
    clear_cache()
    assert cache.is_dir()
    assert list(cache.iterdir()) == []


def test_missing_cache_dir_noop(tmp_path, monkeypatch):
    missing = tmp_path / "does" / "not" / "exist"
    monkeypatch.setenv("CLOAKBROWSER_CACHE_DIR", str(missing))
    clear_cache()
    assert not missing.exists()
    assert not (tmp_path / "does").exists()


def test_idempotent(cache):
    make_build(cache)
    (cache / "license.key").write_text("cb")
    clear_cache()
    clear_cache()
    clear_cache()
    assert (cache / "license.key").read_text() == "cb"
    assert not (cache / "chromium-145.0.7632.159.7").exists()


def test_returns_none(cache):
    make_build(cache)
    assert clear_cache() is None


# ---- larger inputs ----

def test_many_builds_and_many_other_entries(cache):
    builds = [make_build(cache, f"chromium-{i}.0.{i}") for i in range(40)]
    others = []
    for i in range(40):
        f = cache / f"other-{i}.txt"
        f.write_text(str(i))
        others.append(f)
        fd = cache / f"chromium-file-{i}"
        fd.write_text("f")
        others.append(fd)
    clear_cache()
    assert all(not b.exists() for b in builds)
    assert all(o.is_file() for o in others)


def test_large_build_tree(cache):
    b = cache / "chromium-big"
    for i in range(20):
        d = b / f"d{i}"
        d.mkdir(parents=True)
        for j in range(10):
            (d / f"f{j}").write_bytes(b"x" * 1024)
    (cache / "license.key").write_text("cb")
    clear_cache()
    assert not b.exists()
    assert (cache / "license.key").read_text() == "cb"


def test_deeply_nested_build(cache):
    b = cache / "chromium-deep"
    p = b
    for i in range(30):
        p = p / f"n{i}"
    p.mkdir(parents=True)
    (p / "f").write_text("x")
    clear_cache()
    assert not b.exists()


def test_cache_dir_from_env_with_trailing_slash(tmp_path, monkeypatch):
    d = tmp_path / "c"
    d.mkdir()
    monkeypatch.setenv("CLOAKBROWSER_CACHE_DIR", str(d) + os.sep)
    b = make_build(d)
    (d / "license.key").write_text("cb")
    clear_cache()
    assert not b.exists()
    assert (d / "license.key").read_text() == "cb"
