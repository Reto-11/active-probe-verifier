import errno
import os
import shutil
import tarfile
from pathlib import Path, PurePosixPath

import pytest

from securetar import AddFileError, SecureTarArchive, atomic_contents_add


class HookTar(tarfile.TarFile):
    """TarFile that runs callbacks around the moment an item is examined."""

    hook_before = None
    hook_after = None

    def gettarinfo(self, name=None, arcname=None, fileobj=None):
        key = str(arcname if arcname is not None else name)
        if self.hook_before is not None:
            self.hook_before(key)
        info = super().gettarinfo(name, arcname, fileobj)
        if self.hook_after is not None:
            self.hook_after(key)
        return info


def remove(path):
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)


@pytest.fixture
def src(tmp_path):
    root = tmp_path / "src"
    (root / "sub" / "deep").mkdir(parents=True)
    (root / "emptydir").mkdir()
    (root / "a.txt").write_bytes(b"alpha")
    (root / "b.bin").write_bytes(b"0123456789" * 20000)
    (root / "empty.txt").write_bytes(b"")
    for name in ("one", "two", "three"):
        (root / "sub" / f"{name}.txt").write_bytes(name.encode() * 300)
    (root / "sub" / "deep" / "inner.txt").write_bytes(b"inner")
    (root / "sub" / "deep" / "other.txt").write_bytes(b"other")
    (root / "link").symlink_to("a.txt")
    (root / "dirlink").symlink_to("sub")
    (root / "dangling").symlink_to("nowhere")
    return root


def snapshot(root):
    result = {".": ("dir", None)}
    for base, dirs, files in os.walk(root):
        for name in dirs + files:
            path = Path(base, name)
            key = path.relative_to(root).as_posix()
            if path.is_symlink():
                result[key] = ("link", os.readlink(path))
            elif path.is_dir():
                result[key] = ("dir", None)
            else:
                result[key] = ("file", path.read_bytes())
    return result


def read_members(tar):
    result = {}
    for info in tar:
        assert info.name not in result, "duplicate member"
        if info.issym():
            result[info.name] = ("link", info.linkname)
        elif info.isdir():
            result[info.name] = ("dir", None)
        else:
            assert info.isreg()
            result[info.name] = ("file", tar.extractfile(info).read())
    return result


def read(path):
    with tarfile.open(path) as tar:
        return read_members(tar)


def without(snap, gone):
    return {
        key: value
        for key, value in snap.items()
        if key != gone and not key.startswith(gone + "/")
    }


def run(src, file_filter=None, before=None, after=None, mode="w", arcname="."):
    out = src.parent / "out.tar"
    with HookTar.open(out, mode) as tar:
        tar.hook_before = before
        tar.hook_after = after
        atomic_contents_add(
            tar, src, file_filter or (lambda _: False), arcname=arcname
        )
    return read(out)


def remover(src, victim):
    def hook(key):
        if key == victim:
            remove(src / victim)

    return hook


@pytest.mark.parametrize(
    "victim",
    [
        "a.txt",
        "link",
        "dangling",
        "sub/deep/inner.txt",
        "sub",
        "sub/deep",
        "emptydir",
    ],
)
def test_s1_removed_before_it_is_looked_at(src, victim):
    snap = snapshot(src)
    hook = remover(src, victim)

    def file_filter(path):
        hook(path.as_posix())
        return False

    assert run(src, file_filter=file_filter) == without(snap, victim)


@pytest.mark.parametrize(
    "victim", ["a.txt", "sub/one.txt", "link", "sub", "sub/deep"]
)
def test_s1_removed_when_adding_starts(src, victim):
    snap = snapshot(src)
    assert run(src, before=remover(src, victim)) == without(snap, victim)


@pytest.mark.parametrize("victim", ["b.bin", "empty.txt", "sub/deep/inner.txt"])
def test_s1_file_removed_while_being_added(src, victim):
    snap = snapshot(src)
    assert run(src, after=remover(src, victim)) == without(snap, victim)


@pytest.mark.parametrize("victim", ["sub", "sub/deep", "emptydir"])
def test_s1_directory_removed_while_being_processed(src, victim):
    snap = snapshot(src)
    got = run(src, after=remover(src, victim))
    # Whether the directory's own entry remains is not specified.
    got.pop(victim, None)
    assert got == without(snap, victim)


@pytest.mark.parametrize("directory", [".", "sub", "sub/deep"])
def test_s2_siblings_after_removed_item_are_kept(src, directory):
    snap = snapshot(src)
    victims = []

    def before(key):
        if key == "." or victims:
            return
        if PurePosixPath(key).parent.as_posix() == directory:
            victims.append(key)
            remove(src / key)

    got = run(src, before=before)
    assert len(victims) == 1
    assert got == without(snap, victims[0])




def test_s2_all_contents_removed(src):
    def file_filter(path):
        if path.as_posix() != ".":
            for item in list(src.iterdir()):
                remove(item)
        return False

    assert run(src, file_filter=file_filter) == {".": ("dir", None)}


@pytest.mark.parametrize("password", [None, "secret"])
def test_s2_removed_items_in_secure_tar_archive(src, tmp_path, password):
    snap = snapshot(src)

    def file_filter(path):
        if path.as_posix() in ("a.txt", "sub/deep"):
            remove(src / path)
        return False

    out = tmp_path / "secure.tar"
    kwargs = {} if password is None else {"password": password}
    with SecureTarArchive(out, "w", **kwargs) as archive:
        with archive.create_tar("core.tar") as inner:
            atomic_contents_add(inner, src, file_filter, arcname=".")

    expected = without(without(snap, "a.txt"), "sub/deep")
    with SecureTarArchive(out, "r", **kwargs) as archive:
        if password is None:
            with archive.tar.extractfile("core.tar") as fileobj:
                with tarfile.open(fileobj=fileobj, mode="r") as inner:
                    assert read_members(inner) == expected
        else:
            info = archive.tar.getmember("core.tar")
            plain = tmp_path / "plain.tar"
            with archive.extract_tar(info) as decrypted, open(plain, "wb") as dst:
                while data := decrypted.read(10240):
                    dst.write(data)
            assert read(plain) == expected


@pytest.mark.parametrize(
    ("victim", "error"),
    [
        ("a.txt", PermissionError(errno.EACCES, "denied")),
        ("sub", PermissionError(errno.EACCES, "denied")),
        ("sub/deep", OSError(errno.EIO, "io")),
        ("sub/deep/inner.txt", OSError(errno.EIO, "io")),
        ("sub/one.txt", tarfile.TarError("tar")),
    ],
)
def test_s3_other_failures_still_raise(src, victim, error):
    def before(key):
        if key == victim:
            raise error

    with pytest.raises(AddFileError) as excinfo:
        run(src, before=before)
    assert excinfo.value.path == src / victim


def test_s3_failure_not_hidden_by_removed_sibling(src):
    def before(key):
        if key == "sub/one.txt":
            remove(src / key)
        if key == "sub/two.txt":
            raise PermissionError(errno.EACCES, "denied")

    with pytest.raises(AddFileError) as excinfo:
        run(src, before=before)
    assert excinfo.value.path == src / "sub" / "two.txt"


def test_s4_missing_origin_raises(tmp_path):
    origin = tmp_path / "missing"
    with pytest.raises(AddFileError) as excinfo:
        run(origin)
    assert excinfo.value.path == origin


@pytest.mark.parametrize("mode", ["w", "w:gz", "w|"])
def test_s5_nothing_removed_archives_everything(src, mode):
    assert run(src, mode=mode) == snapshot(src)


def test_s5_arcname_prefix(src):
    expected = {
        "data" if key == "." else f"data/{key}": value
        for key, value in snapshot(src).items()
    }
    assert run(src, arcname="data") == expected


def test_s5_filter_excludes_items(src):
    snap = snapshot(src)
    excluded = {"a.txt", "sub/deep"}
    got = run(src, file_filter=lambda path: path.as_posix() in excluded)
    assert got == without(without(snap, "a.txt"), "sub/deep")
