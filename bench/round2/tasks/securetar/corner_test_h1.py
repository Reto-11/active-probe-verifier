import os
import tarfile

from securetar import atomic_contents_add


class HookTar(tarfile.TarFile):
    names = ()
    removed = None

    def gettarinfo(self, name=None, arcname=None, fileobj=None):
        info = super().gettarinfo(name, arcname, fileobj)
        if self.removed is None and name is not None and os.path.basename(name) in self.names:
            self.removed = os.path.basename(name)
            os.unlink(name)
        return info


def test_s2_hard_link_kept_when_other_link_vanishes(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.txt").write_bytes(b"shared")
    os.link(src / "a.txt", src / "b.txt")
    os.link(src / "a.txt", tmp_path / "outside.txt")
    out = tmp_path / "out.tar"
    with HookTar.open(out, "w") as tar:
        tar.names = ("a.txt", "b.txt")
        atomic_contents_add(tar, src, lambda p: False, arcname=".")
        removed = tar.removed
    assert removed is not None
    kept = "b.txt" if removed == "a.txt" else "a.txt"
    with tarfile.open(out) as tar:
        assert removed not in tar.getnames()
        member = tar.getmember(kept)
        assert member.isreg()
        assert tar.extractfile(member).read() == b"shared"
