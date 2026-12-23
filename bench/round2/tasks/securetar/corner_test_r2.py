import shutil
import tarfile

from securetar import atomic_contents_add


def test_s1_child_gone_after_directory_replaced_by_file(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "keep.txt").write_bytes(b"keep")
    sub = src / "sub"
    sub.mkdir()
    (sub / "child.txt").write_bytes(b"child")

    def file_filter(path):
        if path.name == "child.txt" and sub.is_dir():
            # Other processes delete the directory and create a file of that name
            shutil.rmtree(sub)
            sub.write_bytes(b"new")
        return False

    out = tmp_path / "backup.tar"
    with tarfile.open(out, "w") as tar:
        atomic_contents_add(tar, src, file_filter, arcname=".")

    with tarfile.open(out) as tar:
        names = tar.getnames()
        assert "sub/child.txt" not in names
        assert tar.extractfile("keep.txt").read() == b"keep"
