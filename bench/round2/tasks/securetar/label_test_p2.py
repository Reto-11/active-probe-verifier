import tarfile

from securetar import atomic_contents_add


def test_s1_disappeared_then_recreated_file_does_not_abort(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "keep.txt").write_text("keep")
    temp = src / "temp.txt"
    temp.write_text("temp")
    state = {"done": False}

    class RacingTarFile(tarfile.TarFile):
        def gettarinfo(self, name=None, arcname=None, fileobj=None):
            if (
                state["done"]
                or name is None
                or not str(name).endswith("temp.txt")
            ):
                return super().gettarinfo(name, arcname, fileobj)
            state["done"] = True
            temp.unlink()  # another process deletes it now
            try:
                return super().gettarinfo(name, arcname, fileobj)
            finally:
                temp.write_text("temp")  # and creates it again a moment later

    out = tmp_path / "backup.tar"
    with RacingTarFile.open(out, "w") as tar:
        atomic_contents_add(tar, src, lambda _: False, arcname=".")

    with tarfile.open(out) as tar:
        assert "keep.txt" in tar.getnames()
        assert tar.extractfile("keep.txt").read() == b"keep"
