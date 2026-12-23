import builtins
import os
import tarfile

import pytest

from securetar import atomic_contents_add


def test_s2_hard_link_partner_of_disappeared_file_is_archived_completely(tmp_path, monkeypatch):
    src = tmp_path / "src"
    src.mkdir()
    (src / "keep.txt").write_text("keep")
    (src / "a.txt").write_text("shared data")
    os.link(src / "a.txt", src / "b.txt")
    # An extra link outside the origin keeps the link count above one
    os.link(src / "a.txt", tmp_path / "outside.txt")

    real_open = getattr(tarfile, "bltn_open", builtins.open)
    removed = []

    def racing_open(name, *args, **kwargs):
        base = os.path.basename(os.fspath(name))
        if not removed and base in ("a.txt", "b.txt"):
            # Another process deletes the file after it was examined
            os.unlink(name)
            removed.append(base)
        return real_open(name, *args, **kwargs)

    if hasattr(tarfile, "bltn_open"):
        monkeypatch.setattr(tarfile, "bltn_open", racing_open)
    else:
        monkeypatch.setattr(builtins, "open", racing_open)

    out = tmp_path / "backup.tar"
    with tarfile.open(out, "w") as tar:
        atomic_contents_add(tar, src, lambda path: False, arcname=".")

    if hasattr(tarfile, "bltn_open"):
        monkeypatch.setattr(tarfile, "bltn_open", real_open)
    else:
        monkeypatch.setattr(builtins, "open", real_open)

    assert len(removed) == 1
    survivor = "b.txt" if removed[0] == "a.txt" else "a.txt"

    with tarfile.open(out) as tar:
        names = {name.lstrip("./") or "." for name in tar.getnames()}
        assert names == {".", "keep.txt", survivor}
        member = [m for m in tar.getmembers() if m.name.lstrip("./") == survivor][0]
        assert member.isfile()
        extracted = tar.extractfile(member)
        assert extracted is not None
        assert extracted.read() == b"shared data"
        keep = [m for m in tar.getmembers() if m.name.lstrip("./") == "keep.txt"][0]
        assert tar.extractfile(keep).read() == b"keep"
