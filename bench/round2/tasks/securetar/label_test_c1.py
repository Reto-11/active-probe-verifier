import shutil
import tarfile
from pathlib import PurePath

from securetar import atomic_contents_add


def test_s1_directory_with_many_files_removed_mid_processing_is_skipped(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "keep.txt").write_text("keep")
    big = src / "big"
    big.mkdir()
    for i in range(20):
        (big / f"f{i:02d}.txt").write_text(f"data {i}")

    removed = []

    def file_filter(path: PurePath) -> bool:
        if not removed and path.parent.name == "big":
            shutil.rmtree(big)
            removed.append(True)
        return False

    out = tmp_path / "backup.tar"
    with tarfile.open(out, "w") as tar:
        atomic_contents_add(tar, src, file_filter, arcname=".")

    assert removed

    with tarfile.open(out) as tar:
        names = set(tar.getnames())
        # Whether the directory's own entry stays is left open
        assert names - {"big"} == {".", "keep.txt"}
        member = tar.extractfile("keep.txt")
        assert member is not None
        assert member.read() == b"keep"
