import errno
import os
import shutil
import tarfile
from pathlib import Path, PurePath

import pytest

from securetar import AddFileError, atomic_contents_add


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------


class HookTar(tarfile.TarFile):
    """TarFile that can simulate things happening while an item is added."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.before = {}  # Path -> callable, run once before the item is read
        self.after = {}  # Path -> callable, run once after the item was stat'ed
        self.errors = {}  # Path -> exception raised whenever the item is added
        self._fired_before = set()
        self._fired_after = set()

    def _pre(self, name):
        p = Path(name)
        if p in self.errors:
            raise self.errors[p]
        cb = self.before.get(p)
        if cb is not None and p not in self._fired_before:
            self._fired_before.add(p)
            cb()

    def _post(self, name):
        p = Path(name)
        cb = self.after.get(p)
        if cb is not None and p not in self._fired_after:
            self._fired_after.add(p)
            cb()

    def add(self, name, *args, **kwargs):
        self._pre(name)
        return super().add(name, *args, **kwargs)

    def gettarinfo(self, name=None, arcname=None, fileobj=None):
        if name is not None:
            self._pre(name)
        info = super().gettarinfo(name, arcname, fileobj)
        if name is not None:
            self._post(name)
        return info


def remove(path):
    path = Path(path)
    try:
        if path.is_symlink() or path.is_file():
            path.unlink()
        elif path.is_dir():
            shutil.rmtree(path)
    except FileNotFoundError:
        pass


def keep_all(_path):
    return False


def run(tmp_path, src, flt=keep_all, arcname=".", setup=None, name="out.tar"):
    out = tmp_path / name
    with HookTar.open(out, "w") as tar:
        if setup:
            setup(tar)
        atomic_contents_add(tar, src, flt, arcname=arcname)
    return out


def names(out):
    with tarfile.open(out) as tar:
        return set(tar.getnames())


def read_all(out):
    """Fully read the archive; returns {name: bytes or None for non-files}."""
    result = {}
    with tarfile.open(out) as tar:
        for member in tar.getmembers():
            if member.isfile():
                f = tar.extractfile(member)
                result[member.name] = f.read()
            else:
                result[member.name] = None
    return result


def make_item(parent, kind, name):
    p = parent / name
    if kind == "file":
        p.write_text("content-" + name)
    elif kind == "symlink":
        (parent / (name + ".target")).write_text("t")
        p.symlink_to(name + ".target")
    elif kind == "broken_symlink":
        p.symlink_to("does-not-exist")
    elif kind == "empty_dir":
        p.mkdir()
    elif kind == "full_dir":
        p.mkdir()
        (p / "a.txt").write_text("a")
        (p / "sub").mkdir()
        (p / "sub" / "b.txt").write_text("b")
    else:
        raise AssertionError(kind)
    return p


KINDS = ["file", "symlink", "broken_symlink", "empty_dir", "full_dir"]


def make_src(tmp_path, depth=0):
    src = tmp_path / "src"
    src.mkdir()
    (src / "keep.txt").write_text("keep")
    parent = src
    rel = []
    for i in range(depth):
        parent = parent / f"lvl{i}"
        parent.mkdir()
        rel.append(f"lvl{i}")
        (parent / f"keep{i}.txt").write_text(f"keep{i}")
    return src, parent, rel


def expected_keeps(depth):
    out = {"keep.txt"}
    rel = []
    for i in range(depth):
        rel.append(f"lvl{i}")
        out.add("/".join(rel))
        out.add("/".join(rel + [f"keep{i}.txt"]))
    return out


# --------------------------------------------------------------------------
# reported case and simple variations (filter-triggered removal)
# --------------------------------------------------------------------------


def test_reported_file_removed_in_filter(tmp_path):
    src = tmp_path / "data"
    src.mkdir()
    (src / "keep.txt").write_text("keep")
    (src / "temp.txt").write_text("temp")

    def flt(path):
        if path.name == "temp.txt":
            (src / "temp.txt").unlink()
        return False

    out = run(tmp_path, src, flt)
    assert names(out) == {".", "keep.txt"}
    assert read_all(out)["keep.txt"] == b"keep"


def test_symlink_removed_in_filter(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "keep.txt").write_text("keep")
    (src / "target.txt").write_text("x")
    (src / "link").symlink_to("target.txt")

    def flt(path):
        if path.name == "link":
            (src / "link").unlink()
        return False

    out = run(tmp_path, src, flt)
    assert names(out) == {".", "keep.txt", "target.txt"}


def test_broken_symlink_removed_in_filter(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "keep.txt").write_text("keep")
    (src / "link").symlink_to("nowhere")

    def flt(path):
        if path.name == "link":
            (src / "link").unlink()
        return False

    out = run(tmp_path, src, flt)
    assert names(out) == {".", "keep.txt"}


def test_empty_dir_removed_in_filter(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "keep.txt").write_text("keep")
    (src / "gone").mkdir()

    def flt(path):
        if path.name == "gone":
            (src / "gone").rmdir()
        return False

    out = run(tmp_path, src, flt)
    assert names(out) == {".", "keep.txt"}


def test_dir_with_contents_removed_in_filter(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "keep.txt").write_text("keep")
    make_item(src, "full_dir", "gone")

    def flt(path):
        if path.name == "gone":
            shutil.rmtree(src / "gone")
        return False

    out = run(tmp_path, src, flt)
    assert names(out) == {".", "keep.txt"}


def test_deep_file_removed_in_filter(tmp_path):
    src = tmp_path / "src"
    deep = src / "a" / "b" / "c" / "d"
    deep.mkdir(parents=True)
    (deep / "keep.txt").write_text("k")
    (deep / "temp.txt").write_text("t")
    (src / "top.txt").write_text("top")

    def flt(path):
        if path.name == "temp.txt":
            (deep / "temp.txt").unlink()
        return False

    out = run(tmp_path, src, flt)
    assert names(out) == {
        ".",
        "top.txt",
        "a",
        "a/b",
        "a/b/c",
        "a/b/c/d",
        "a/b/c/d/keep.txt",
    }


def test_deep_dir_with_contents_removed_in_filter(tmp_path):
    src = tmp_path / "src"
    base = src / "a" / "b"
    base.mkdir(parents=True)
    (base / "keep.txt").write_text("k")
    make_item(base, "full_dir", "gone")

    def flt(path):
        if path.name == "gone":
            shutil.rmtree(base / "gone")
        return False

    out = run(tmp_path, src, flt)
    assert names(out) == {".", "a", "a/b", "a/b/keep.txt"}


def test_removed_item_that_filter_excludes_is_fine(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "keep.txt").write_text("keep")
    (src / "temp.txt").write_text("temp")

    def flt(path):
        if path.name == "temp.txt":
            (src / "temp.txt").unlink()
            return True
        return False

    out = run(tmp_path, src, flt)
    assert names(out) == {".", "keep.txt"}


def test_custom_arcname_with_removal(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "keep.txt").write_text("keep")
    make_item(src, "full_dir", "gone")
    (src / "temp.txt").write_text("t")

    def flt(path):
        if path.name in ("gone", "temp.txt"):
            remove(src / path.name)
        return False

    out = run(tmp_path, src, flt, arcname="backup")
    assert names(out) == {"backup", "backup/keep.txt"}


# --------------------------------------------------------------------------
# removal while the item itself is being added
# --------------------------------------------------------------------------


@pytest.mark.parametrize("depth", [0, 1, 4])
@pytest.mark.parametrize("mode", ["before", "after"])
@pytest.mark.parametrize("kind", KINDS)
def test_item_vanishes_while_being_added(tmp_path, kind, mode, depth):
    src, parent, rel = make_src(tmp_path, depth)
    target = make_item(parent, kind, "victim")
    (parent / "zz_after.txt").write_text("after")
    (parent / "aa_before.txt").write_text("before")

    def setup(tar):
        hooks = tar.before if mode == "before" else tar.after
        hooks[target] = lambda: remove(target)

    out = run(tmp_path, src, setup=setup)
    got = names(out)
    prefix = "/".join(rel + [""]) if rel else ""

    assert expected_keeps(depth) <= got
    assert prefix + "zz_after.txt" in got
    assert prefix + "aa_before.txt" in got
    if mode == "before" or kind == "file":
        assert prefix + "victim" not in got
    # nothing from inside a vanished directory may be left dangling wrongly
    assert not any(n.startswith(prefix + "victim/") for n in got) or (
        mode == "after" and kind == "full_dir"
    ) is False
    read_all(out)  # fully readable


def test_file_vanishes_between_stat_and_open_leaves_valid_archive(tmp_path):
    src, parent, _ = make_src(tmp_path, 0)
    victim = make_item(parent, "file", "victim")
    for i in range(5):
        (src / f"f{i}.txt").write_text(f"f{i}")

    def setup(tar):
        tar.after[victim] = lambda: remove(victim)

    out = run(tmp_path, src, setup=setup)
    content = read_all(out)
    assert "victim" not in content
    for i in range(5):
        assert content[f"f{i}.txt"] == f"f{i}".encode()


# --------------------------------------------------------------------------
# directory disappears while being processed
# --------------------------------------------------------------------------


def test_directory_vanishes_mid_processing_keeps_already_archived(tmp_path):
    src = tmp_path / "src"
    d = src / "d"
    d.mkdir(parents=True)
    for n in ("one", "two", "three"):
        (d / n).write_text("data-" + n)
    (src / "other.txt").write_text("other")

    seen = []

    def flt(path):
        if path.parent.name == "d" and len(path.parts) >= 2:
            seen.append(path.name)
            if len(seen) == 3:
                shutil.rmtree(d)
        return False

    out = run(tmp_path, src, flt)
    content = read_all(out)
    assert len(seen) == 3
    assert "d" in content
    assert "other.txt" in content
    for n in seen[:2]:
        assert content[f"d/{n}"] == f"data-{n}".encode()
    assert f"d/{seen[2]}" not in content


def test_directory_vanishes_after_its_header_added(tmp_path):
    src, parent, _ = make_src(tmp_path, 0)
    d = make_item(parent, "full_dir", "d")
    (src / "later.txt").write_text("later")

    def setup(tar):
        tar.after[d] = lambda: shutil.rmtree(d)

    out = run(tmp_path, src, setup=setup)
    got = names(out)
    assert {".", "keep.txt", "later.txt"} <= got
    assert not any(n.startswith("d/") for n in got)
    read_all(out)


def test_nested_directory_vanishes_mid_processing(tmp_path):
    src = tmp_path / "src"
    inner = src / "a" / "b"
    inner.mkdir(parents=True)
    for n in ("x", "y", "z"):
        (inner / n).write_text(n)
    (src / "a" / "side.txt").write_text("side")
    (src / "top.txt").write_text("top")

    seen = []

    def flt(path):
        if path.parent.name == "b":
            seen.append(path.name)
            if len(seen) == 2:
                shutil.rmtree(src / "a")
        return False

    out = run(tmp_path, src, flt)
    got = names(out)
    assert {".", "top.txt", "a", "a/b"} <= got
    assert f"a/b/{seen[0]}" in got
    assert f"a/b/{seen[1]}" not in got
    read_all(out)


def test_all_other_siblings_vanish_after_first(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    for kind, n in zip(KINDS * 2, range(10)):
        make_item(src, kind, f"item{n}")
    first = []

    def flt(path):
        if str(path) == ".":
            return False
        if not first:
            first.append(path.name)
            for child in list(src.iterdir()):
                if child.name != path.name:
                    remove(child)
        return False

    out = run(tmp_path, src, flt)
    got = names(out)
    assert got == {".", first[0]} or (
        # the surviving item may itself be a directory with children
        got >= {".", first[0]}
        and all(n == first[0] or n.startswith(first[0] + "/") for n in got - {"."})
    )
    read_all(out)


def test_everything_removed_leaves_only_root(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    for kind, n in zip(KINDS, range(5)):
        make_item(src, kind, f"item{n}")
    state = {"done": False}

    def flt(path):
        if str(path) != "." and not state["done"]:
            state["done"] = True
            for child in list(src.iterdir()):
                remove(child)
        return False

    out = run(tmp_path, src, flt)
    got = names(out)
    assert "." in got
    assert len(got) <= 2  # root plus possibly the one item visited first
    read_all(out)


def test_multiple_different_removals_do_not_affect_survivors(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    victims = {}
    for kind in KINDS:
        victims[f"v_{kind}"] = make_item(src, kind, f"v_{kind}")
    survivors = {}
    for i in range(6):
        p = src / f"s{i}.txt"
        p.write_text(f"s{i}")
        survivors[p.name] = f"s{i}".encode()
    (src / "sd").mkdir()
    (src / "sd" / "inner.txt").write_text("inner")

    def flt(path):
        if path.name in victims:
            remove(victims[path.name])
        return False

    out = run(tmp_path, src, flt)
    content = read_all(out)
    for n, data in survivors.items():
        assert content[n] == data
    assert content["sd/inner.txt"] == b"inner"
    for v in victims:
        assert v not in content
        assert not any(n.startswith(v + "/") for n in content)


# --------------------------------------------------------------------------
# origin directory missing
# --------------------------------------------------------------------------


def test_missing_origin_raises_add_file_error(tmp_path):
    missing = tmp_path / "does-not-exist"
    out = tmp_path / "out.tar"
    with tarfile.open(out, "w") as tar:
        with pytest.raises(AddFileError) as exc:
            atomic_contents_add(tar, missing, keep_all, arcname=".")
    assert Path(exc.value.path) == missing


def test_missing_origin_with_arcname_raises_add_file_error(tmp_path):
    missing = tmp_path / "nope" / "deeper"
    out = tmp_path / "out.tar"
    with tarfile.open(out, "w") as tar:
        with pytest.raises(AddFileError) as exc:
            atomic_contents_add(tar, missing, keep_all, arcname="backup")
    assert Path(exc.value.path) == missing


def test_origin_removed_before_call_not_empty_backup(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "f").write_text("x")
    shutil.rmtree(src)
    with tarfile.open(tmp_path / "o.tar", "w") as tar:
        with pytest.raises(AddFileError):
            atomic_contents_add(tar, src, keep_all)


# --------------------------------------------------------------------------
# genuine failures still raise AddFileError with the right path
# --------------------------------------------------------------------------


@pytest.mark.parametrize("kind", ["file", "empty_dir", "full_dir", "symlink"])
@pytest.mark.parametrize("depth", [0, 1, 4])
def test_permission_error_raises_with_item_path(tmp_path, kind, depth):
    src, parent, _ = make_src(tmp_path, depth)
    target = make_item(parent, kind, "bad")

    def setup(tar):
        tar.errors[target] = PermissionError(errno.EACCES, "Permission denied")

    with pytest.raises(AddFileError) as exc:
        run(tmp_path, src, setup=setup)
    assert Path(exc.value.path) == target


@pytest.mark.parametrize("exc_obj", [
    OSError(errno.EIO, "Input/output error"),
    tarfile.TarError("tar problem"),
    PermissionError(errno.EPERM, "Operation not permitted"),
    OSError(errno.ENOSPC, "No space left on device"),
])
def test_other_errors_raise_add_file_error(tmp_path, exc_obj):
    src, parent, _ = make_src(tmp_path, 2)
    target = make_item(parent, "file", "bad")

    def setup(tar):
        tar.errors[target] = exc_obj

    with pytest.raises(AddFileError) as exc:
        run(tmp_path, src, setup=setup)
    assert Path(exc.value.path) == target


def test_error_on_origin_itself_reports_origin(tmp_path):
    src, _, _ = make_src(tmp_path, 1)

    def setup(tar):
        tar.errors[src] = PermissionError(errno.EACCES, "Permission denied")

    with pytest.raises(AddFileError) as exc:
        run(tmp_path, src, setup=setup)
    assert Path(exc.value.path) == src


def test_real_error_still_raised_after_a_vanished_item(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "gone.txt").write_text("g")
    bad = src / "bad.txt"
    bad.write_text("b")

    def flt(path):
        if path.name == "gone.txt":
            remove(src / "gone.txt")
        return False

    def setup(tar):
        tar.errors[bad] = PermissionError(errno.EACCES, "Permission denied")

    with pytest.raises(AddFileError) as exc:
        run(tmp_path, src, flt, setup=setup)
    assert Path(exc.value.path) == bad


def test_real_error_on_directory_not_swallowed_by_vanish_handling(tmp_path):
    src = tmp_path / "src"
    d = src / "x" / "y"
    d.mkdir(parents=True)
    (d / "f").write_text("f")

    def setup(tar):
        tar.errors[d] = OSError(errno.EIO, "Input/output error")

    with pytest.raises(AddFileError) as exc:
        run(tmp_path, src, setup=setup)
    assert Path(exc.value.path) == d


@pytest.mark.skipif(not hasattr(os, "geteuid"), reason="posix only")
def test_unreadable_directory_raises(tmp_path):
    src = tmp_path / "src"
    locked = src / "locked"
    locked.mkdir(parents=True)
    (locked / "f").write_text("f")
    os.chmod(locked, 0)
    try:
        try:
            os.listdir(locked)
        except PermissionError:
            pass
        else:
            pytest.skip("permissions not enforced (running as root?)")
        with pytest.raises(AddFileError) as exc:
            run(tmp_path, src)
        assert Path(exc.value.path) == locked
    finally:
        os.chmod(locked, 0o755)


@pytest.mark.skipif(not hasattr(os, "geteuid"), reason="posix only")
def test_unreadable_file_raises(tmp_path):
    src = tmp_path / "src"
    sub = src / "sub"
    sub.mkdir(parents=True)
    f = sub / "secret"
    f.write_text("s")
    os.chmod(f, 0)
    try:
        try:
            open(f, "rb").close()
        except PermissionError:
            pass
        else:
            pytest.skip("permissions not enforced (running as root?)")
        with pytest.raises(AddFileError) as exc:
            run(tmp_path, src)
        assert Path(exc.value.path) == f
    finally:
        os.chmod(f, 0o644)


# --------------------------------------------------------------------------
# unchanged behaviour when nothing disappears
# --------------------------------------------------------------------------


def test_plain_tree_archived_with_contents(tmp_path):
    src = tmp_path / "src"
    (src / "a" / "b").mkdir(parents=True)
    (src / "top.txt").write_text("top")
    (src / "a" / "mid.txt").write_text("mid")
    (src / "a" / "b" / "low.txt").write_bytes(b"\x00\x01\x02" * 1000)

    out = run(tmp_path, src)
    content = read_all(out)
    assert set(content) == {
        ".", "top.txt", "a", "a/mid.txt", "a/b", "a/b/low.txt",
    }
    assert content["top.txt"] == b"top"
    assert content["a/b/low.txt"] == b"\x00\x01\x02" * 1000


def test_empty_directories_are_archived(tmp_path):
    src = tmp_path / "src"
    (src / "empty").mkdir(parents=True)
    (src / "x" / "y" / "empty2").mkdir(parents=True)

    out = run(tmp_path, src)
    assert names(out) == {".", "empty", "x", "x/y", "x/y/empty2"}
    with tarfile.open(out) as tar:
        assert tar.getmember("empty").isdir()
        assert tar.getmember("x/y/empty2").isdir()


def test_empty_origin_directory(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    out = run(tmp_path, src)
    assert names(out) == {"."}


def test_excluded_items_not_archived_and_dirs_not_descended(tmp_path):
    src = tmp_path / "src"
    (src / "skipdir" / "inner").mkdir(parents=True)
    (src / "skipdir" / "inner" / "f").write_text("f")
    (src / "keep").mkdir()
    (src / "keep" / "a.log").write_text("log")
    (src / "keep" / "a.txt").write_text("txt")
    (src / "skipfile").write_text("s")

    seen = []

    def flt(path):
        seen.append(path)
        return path.name in ("skipdir", "skipfile", "a.log")

    out = run(tmp_path, src, flt)
    assert names(out) == {".", "keep", "keep/a.txt"}
    assert not any("inner" in p.parts for p in seen)


def test_filter_receives_relative_pure_paths(tmp_path):
    src = tmp_path / "src"
    (src / "d").mkdir(parents=True)
    (src / "d" / "f").write_text("f")
    seen = []

    def flt(path):
        seen.append(path)
        return False

    run(tmp_path, src, flt, arcname="bk")
    assert all(isinstance(p, PurePath) for p in seen)
    assert {p.as_posix() for p in seen} >= {"bk", "bk/d", "bk/d/f"}
    assert not any(p.is_absolute() for p in seen)


def test_excluding_origin_writes_nothing(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "f").write_text("f")
    out = run(tmp_path, src, lambda p: True)
    assert names(out) == set()


def test_symlinks_stored_as_links(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "real.txt").write_text("real")
    (src / "link").symlink_to("real.txt")
    (src / "broken").symlink_to("missing-target")
    (src / "realdir").mkdir()
    (src / "realdir" / "inside.txt").write_text("in")
    (src / "dirlink").symlink_to("realdir")

    out = run(tmp_path, src)
    got = names(out)
    assert got == {
        ".", "real.txt", "link", "broken", "realdir",
        "realdir/inside.txt", "dirlink",
    }
    with tarfile.open(out) as tar:
        assert tar.getmember("link").issym()
        assert tar.getmember("link").linkname == "real.txt"
        assert tar.getmember("broken").issym()
        assert tar.getmember("broken").linkname == "missing-target"
        assert tar.getmember("dirlink").issym()
        assert tar.getmember("dirlink").linkname == "realdir"


def test_custom_arcname_without_removal(tmp_path):
    src = tmp_path / "src"
    (src / "d").mkdir(parents=True)
    (src / "d" / "f").write_text("f")
    out = run(tmp_path, src, arcname="backup/data")
    assert {"backup/data", "backup/data/d", "backup/data/d/f"} <= names(out)


def test_each_member_archived_once(tmp_path):
    src = tmp_path / "src"
    (src / "a" / "b").mkdir(parents=True)
    (src / "a" / "b" / "f").write_text("f")
    out = run(tmp_path, src)
    with tarfile.open(out) as tar:
        all_names = tar.getnames()
    assert len(all_names) == len(set(all_names))


# --------------------------------------------------------------------------
# larger inputs
# --------------------------------------------------------------------------


def build_big(src, dirs=20, files=15):
    expected = {}
    for d in range(dirs):
        dd = src / f"dir{d}" / "nested"
        dd.mkdir(parents=True)
        for f in range(files):
            p = src / f"dir{d}" / f"f{f}.txt"
            p.write_text(f"{d}-{f}")
            expected[f"dir{d}/f{f}.txt"] = f"{d}-{f}".encode()
            q = dd / f"n{f}.txt"
            q.write_text(f"n{d}-{f}")
            expected[f"dir{d}/nested/n{f}.txt"] = f"n{d}-{f}".encode()
    return expected


def test_large_tree_unchanged(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    expected = build_big(src)
    out = run(tmp_path, src)
    content = read_all(out)
    for n, data in expected.items():
        assert content[n] == data
    dirs = {n for n, v in content.items() if v is None}
    assert "." in dirs and "dir0" in dirs and "dir19/nested" in dirs
    assert len(content) == len(expected) + 20 * 2 + 1


def test_large_tree_with_many_vanishing_items(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    expected = build_big(src)
    doomed_dirs = {f"dir{d}" for d in range(0, 20, 3)}
    doomed_files = {f"f{f}.txt" for f in range(0, 15, 4)}

    def flt(path):
        parts = path.parts
        if len(parts) == 2 and parts[0] in doomed_dirs and parts[1] == "f7.txt":
            # whole directory disappears while it is being processed
            remove(src / parts[0])
        elif len(parts) == 2 and parts[1] in doomed_files:
            remove(src / parts[0] / parts[1])
        elif len(parts) == 3 and parts[2] == "n5.txt":
            remove(src / parts[0] / "nested" / "n5.txt")
        return False

    out = run(tmp_path, src, flt)
    content = read_all(out)

    # everything that still exists on disk at the end must be archived intact
    for dirpath, _dirs, files in os.walk(src):
        rel_dir = Path(dirpath).relative_to(src).as_posix()
        assert rel_dir in content
        for f in files:
            rel = f if rel_dir == "." else f"{rel_dir}/{f}"
            assert content[rel] == (Path(dirpath) / f).read_bytes()
    # nothing outside the original tree appears
    for n in content:
        assert n == "." or n in expected or "/" not in n or n.rsplit("/", 1)[0] in (
            {f"dir{d}" for d in range(20)} | {f"dir{d}/nested" for d in range(20)}
        )
    # non-doomed directories are complete apart from the explicitly removed files
    for d in range(20):
        if f"dir{d}" in doomed_dirs:
            continue
        for f in range(15):
            if f"f{f}.txt" not in doomed_files:
                assert f"dir{d}/f{f}.txt" in content
            if f != 5:
                assert f"dir{d}/nested/n{f}.txt" in content


def test_wide_directory_with_half_removed(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    for i in range(300):
        (src / f"f{i:03}.txt").write_text(str(i))

    def flt(path):
        if path.name.startswith("f") and int(path.name[1:4]) % 2 == 1:
            remove(src / path.name)
        return False

    out = run(tmp_path, src, flt)
    content = read_all(out)
    for i in range(0, 300, 2):
        assert content[f"f{i:03}.txt"] == str(i).encode()
    assert not any(int(n[1:4]) % 2 == 1 for n in content if n != ".")


def test_deep_chain_with_leaf_removed(tmp_path):
    src = tmp_path / "src"
    cur = src
    for i in range(30):
        cur = cur / f"d{i}"
    cur.mkdir(parents=True)
    (cur / "keep").write_text("keep")
    (cur / "temp").write_text("temp")

    def flt(path):
        if path.name == "temp":
            (cur / "temp").unlink()
        return False

    out = run(tmp_path, src, flt)
    got = names(out)
    leaf = "/".join(f"d{i}" for i in range(30))
    assert f"{leaf}/keep" in got
    assert f"{leaf}/temp" not in got
    read_all(out)
