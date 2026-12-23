import io
import os
import tarfile

from securetar import AddFileError, atomic_contents_add


def test_s2_partial_member_does_not_corrupt_archive(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    contents = {"one.bin": b"1" * 1_000_000, "two.bin": b"2" * 1_000_000}
    for name, data in contents.items():
        (src / name).write_bytes(data)
    state = {"victim": None, "armed": False}

    class Output(io.BytesIO):
        def write(self, data):
            written = super().write(data)
            if state["armed"]:
                # Another process empties and deletes the file being added.
                state["armed"] = False
                victim = src / state["victim"]
                os.truncate(victim, 0)
                victim.unlink()
            return written

    def file_filter(path):
        if path.name in contents and state["victim"] is None:
            state["victim"] = path.name
            state["armed"] = True
        return False

    out = Output()
    tar = tarfile.open(fileobj=out, mode="w")
    try:
        atomic_contents_add(tar, src, file_filter, arcname=".")
    except AddFileError:
        # Reporting the short read is acceptable; silent corruption is not.
        return
    tar.close()

    other = next(name for name in contents if name != state["victim"])
    with tarfile.open(fileobj=io.BytesIO(out.getvalue())) as result:
        assert other in result.getnames()
        assert result.extractfile(other).read() == contents[other]
