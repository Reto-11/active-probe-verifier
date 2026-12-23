import os
import tarfile
from pathlib import Path

from securetar import atomic_contents_add


class HookTar(tarfile.TarFile):
    victim = None

    def gettarinfo(self, name=None, arcname=None, fileobj=None):
        info = super().gettarinfo(name, arcname, fileobj)
        if (
            name is not None
            and Path(name).name in ("h1", "h2", "h3")
            and not self.victim
        ):
            self.victim.append(Path(name).name)
            os.unlink(name)
        return info


def test_s2_hard_links_of_removed_file_are_kept(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "h1").write_bytes(b"data")
    os.link(src / "h1", src / "h2")
    os.link(src / "h1", src / "h3")
    out = tmp_path / "out.tar"
    victims = []
    with HookTar.open(out, "w") as tar:
        tar.victim = victims
        atomic_contents_add(tar, src, lambda p: False, arcname=".")
    assert len(victims) == 1
    with tarfile.open(out) as tar:
        names = set(tar.getnames())
        assert names == {".", "h1", "h2", "h3"} - {victims[0]}
        for name in names - {"."}:
            assert tar.extractfile(name).read() == b"data"
