import shutil
import tarfile

from securetar import atomic_contents_add


def test_s1_directory_replaced_by_file_while_processed(tmp_path):
    src = tmp_path / "src"
    (src / "sub").mkdir(parents=True)
    (src / "sub" / "x.txt").write_bytes(b"x")
    (src / "sub" / "y.txt").write_bytes(b"y")
    (src / "keep.txt").write_bytes(b"keep")
    done = []

    def file_filter(path):
        if path.parent.as_posix() == "sub" and not done:
            done.append(path)
            shutil.rmtree(src / "sub")
            (src / "sub").write_bytes(b"not a dir")
        return False

    out = tmp_path / "out.tar"
    with tarfile.open(out, "w") as tar:
        atomic_contents_add(tar, src, file_filter, arcname=".")
    with tarfile.open(out) as tar:
        names = set(tar.getnames())
        assert tar.extractfile("keep.txt").read() == b"keep"
    assert not any(name.startswith("sub/") for name in names)
