import tarfile

from securetar import atomic_contents_add


def _names(path):
    with tarfile.open(path) as tar:
        return set(tar.getnames())


def test_removed_file_is_skipped(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "keep.txt").write_text("keep")
    (src / "temp.txt").write_text("temp")

    def file_filter(path):
        if path.name == "temp.txt":
            (src / "temp.txt").unlink()
        return False

    out = tmp_path / "backup.tar"
    with tarfile.open(out, "w") as tar:
        atomic_contents_add(tar, src, file_filter, arcname=".")

    assert _names(out) == {".", "keep.txt"}


def test_removed_directory_is_skipped(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "keep.txt").write_text("keep")
    (src / "tempdir").mkdir()

    def file_filter(path):
        if path.name == "tempdir":
            (src / "tempdir").rmdir()
        return False

    out = tmp_path / "backup.tar"
    with tarfile.open(out, "w") as tar:
        atomic_contents_add(tar, src, file_filter, arcname=".")

    assert _names(out) == {".", "keep.txt"}
