import os
import tarfile
from pathlib import Path

from securetar import atomic_contents_add


def test_s2_hard_linked_file_kept_when_other_link_vanishes(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "h1").write_bytes(b"shared")
    os.link(src / "h1", src / "h2")
    os.link(src / "h1", tmp_path / "outside")
    removed = []

    class HookTar(tarfile.TarFile):
        def gettarinfo(self, name=None, arcname=None, fileobj=None):
            info = super().gettarinfo(name, arcname, fileobj)
            p = Path(name)
            if not removed and p.name in ("h1", "h2"):
                removed.append(p.name)
                p.unlink()
            return info

    out = tmp_path / "out.tar"
    with HookTar.open(out, "w") as tar:
        atomic_contents_add(tar, src, lambda _: False, arcname=".")

    assert len(removed) == 1
    kept = "h2" if removed[0] == "h1" else "h1"
    with tarfile.open(out) as tar:
        names = tar.getnames()
        assert removed[0] not in names
        member = tar.getmember(kept)
        assert member.isreg()
        assert tar.extractfile(member).read() == b"shared"
