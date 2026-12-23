import errno
import io
import tarfile

import pytest

from securetar import AddFileError, atomic_contents_add


def test_s3_write_error_not_hidden_by_deleted_item(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    temp = src / "temp.txt"
    temp.write_text("temp")
    state = {"armed": False}

    class FullDisk(io.BytesIO):
        def write(self, data):
            if state["armed"]:
                # The item is deleted, and independently the disk is full.
                temp.unlink(missing_ok=True)
                raise OSError(errno.ENOSPC, "No space left on device")
            return super().write(data)

    def file_filter(path):
        if path.name == "temp.txt":
            state["armed"] = True
        return False

    tar = tarfile.open(fileobj=FullDisk(), mode="w")
    try:
        with pytest.raises(AddFileError) as exc_info:
            atomic_contents_add(tar, src, file_filter, arcname=".")
    finally:
        state["armed"] = False
        tar.close()

    assert exc_info.value.path == temp
