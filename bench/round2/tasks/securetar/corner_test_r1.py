import os
import tarfile

from securetar import atomic_contents_add


def test_s2_remaining_hardlinks_keep_their_content(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    names = ["l1.txt", "l2.txt", "l3.txt"]
    (src / names[0]).write_bytes(b"payload")
    os.link(src / names[0], src / names[1])
    os.link(src / names[0], src / names[2])

    removed = []

    class RacingTarFile(tarfile.TarFile):
        def gettarinfo(self, name=None, arcname=None, fileobj=None):
            info = super().gettarinfo(name, arcname, fileobj)
            if not removed and info is not None and info.isreg():
                # Another process deletes the first link while it is being added
                base = info.name.rsplit("/", 1)[-1]
                removed.append(base)
                (src / base).unlink()
            return info

    out = tmp_path / "backup.tar"
    with RacingTarFile.open(out, "w") as tar:
        atomic_contents_add(tar, src, lambda path: False, arcname=".")

    remaining = [name for name in names if (src / name).exists()]
    assert len(remaining) >= 2

    with tarfile.open(out) as tar:
        archived = set(tar.getnames())
        for name in remaining:
            assert name in archived
            member = tar.getmember(name)
            if member.islnk():
                assert member.linkname in archived, (
                    f"{name} links to {member.linkname}, which is not archived"
                )
            assert tar.extractfile(member).read() == b"payload"
