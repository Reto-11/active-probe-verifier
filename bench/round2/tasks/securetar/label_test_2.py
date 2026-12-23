import errno
import os
import shutil
import tarfile
from pathlib import Path, PurePath

import pytest

from securetar import AddFileError, atomic_contents_add


def _key(p):
    return os.path.normpath(os.path.abspath(os.fspath(p)))


class HookTar(tarfile.TarFile):
    hook_before = None
    hook_after = None
    hook_fail = None

    def gettarinfo(self, name=None, arcname=None, fileobj=None):
        key = None
        if name is not None:
            key = _key(name)
        elif fileobj is not None and isinstance(getattr(fileobj, 'name', None), str):
            key = _key(fileobj.name)
        fail = self.hook_fail or {}
        before = self.hook_before or {}
        after = self.hook_after or {}
        if key in fail:
            raise fail[key]()
        if key in before:
            before.pop(key)()
        info = super().gettarinfo(name, arcname, fileobj)
        if key in after:
            after.pop(key)()
        return info


def _w(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text if isinstance(text, bytes) else text.encode())


def _rm(p):
    if p.is_symlink() or p.is_file():
        p.unlink()
    elif p.exists():
        shutil.rmtree(p)


def _raise(exc):
    def f():
        raise exc
    return f


def _entries(path):
    out = {}
    with tarfile.open(path) as tar:
        for m in tar.getmembers():
            if m.issym():
                out[m.name] = ('sym', m.linkname)
            elif m.isdir():
                out[m.name] = ('dir', None)
            elif m.isfile():
                out[m.name] = ('file', tar.extractfile(m).read())
            else:
                out[m.name] = ('other', None)
    return out


def _tree(src, arcname='.'):
    exp = {arcname: ('dir', None)}

    def rec(d, arc):
        for child in sorted(d.iterdir()):
            name = PurePath(arc, child.name).as_posix()
            if child.is_symlink():
                exp[name] = ('sym', os.readlink(child))
            elif child.is_dir():
                exp[name] = ('dir', None)
                rec(child, name)
            else:
                exp[name] = ('file', child.read_bytes())

    rec(src, arcname)
    return exp


def _check(out, src, arcname='.', maybe=None):
    got = _entries(out)
    exp = _tree(src, arcname)
    for name, val in exp.items():
        assert name in got, name
        assert got[name] == val, name
    maybe = maybe or {}
    for name in set(got) - set(exp):
        assert name in maybe, name
        if maybe[name] is not None:
            assert got[name] == maybe[name], name
    return got


def _no_filter(p):
    return False


def _run(src, out, file_filter=_no_filter, arcname='.', before=None, after=None, fail=None):
    with HookTar.open(out, 'w') as tar:
        tar.hook_before = {_key(k): v for k, v in (before or {}).items()}
        tar.hook_after = {_key(k): v for k, v in (after or {}).items()}
        tar.hook_fail = {_key(k): v for k, v in (fail or {}).items()}
        atomic_contents_add(tar, src, file_filter, arcname=arcname)


def _src(tmp_path, name='src'):
    src = tmp_path / name
    src.mkdir()
    return src


IS_ROOT = hasattr(os, 'geteuid') and os.geteuid() == 0


# ---------------- S1 ----------------

def test_s1_filter_removes_mixed_items_before_their_turn(tmp_path):
    src = _src(tmp_path)
    _w(src / 'keep1.txt', 'k1')
    _w(src / 'keep2.txt', 'k2')
    _w(src / 'keepdir' / 'inner.txt', 'in')
    _w(src / 'gonefile.txt', 'g')
    _w(src / 'gonedir' / 'a' / 'b.txt', 'b')
    (src / 'goneempty').mkdir()
    os.symlink('keep1.txt', src / 'gonelink')
    done = []

    def ff(p):
        if not done and str(p) != '.':
            done.append(p)
            for c in list(src.iterdir()):
                if c.name.startswith('gone'):
                    _rm(c)
        return False

    out = tmp_path / 'out.tar'
    _run(src, out, ff)
    assert _entries(out) == {
        '.': ('dir', None),
        'keep1.txt': ('file', b'k1'),
        'keep2.txt': ('file', b'k2'),
        'keepdir': ('dir', None),
        'keepdir/inner.txt': ('file', b'in'),
    }


def test_s1_file_removed_by_filter_at_depth(tmp_path):
    src = _src(tmp_path)
    _w(src / 'top.txt', 't')
    deep = src / 'a' / 'b' / 'c'
    _w(deep / 'keep.txt', 'k')
    _w(deep / 'gone.txt', 'g')

    def ff(p):
        if p == PurePath('a/b/c/gone.txt'):
            (deep / 'gone.txt').unlink()
        return False

    out = tmp_path / 'out.tar'
    _run(src, out, ff)
    got = _check(out, src)
    assert 'a/b/c/gone.txt' not in got
    assert got['a/b/c/keep.txt'] == ('file', b'k')


def test_s1_file_vanishes_when_stat_is_taken(tmp_path):
    src = _src(tmp_path)
    target = src / 'd' / 'gone.txt'
    _w(target, 'gone')
    _w(src / 'd' / 'keep.txt', 'keep')
    _w(src / 'other.txt', 'o')
    out = tmp_path / 'out.tar'
    _run(src, out, before={target: target.unlink})
    got = _check(out, src, maybe={'d/gone.txt': ('file', b'gone')})
    assert got['d/keep.txt'] == ('file', b'keep')
    assert got['other.txt'] == ('file', b'o')


def test_s1_file_vanishes_after_stat_before_read(tmp_path):
    src = _src(tmp_path)
    target = src / 'd' / 'e' / 'gone.txt'
    _w(target, 'gone')
    _w(src / 'd' / 'e' / 'keep.txt', 'keep')
    _w(src / 'z.txt', 'z')
    out = tmp_path / 'out.tar'
    _run(src, out, after={target: target.unlink})
    got = _check(out, src, maybe={'d/e/gone.txt': ('file', b'gone')})
    assert got['d/e/keep.txt'] == ('file', b'keep')


def test_s1_symlink_vanishes_while_being_added(tmp_path):
    src = _src(tmp_path)
    _w(src / 't.txt', 't')
    link = src / 'l' / 'link'
    link.parent.mkdir()
    os.symlink('../t.txt', link)
    _w(src / 'l' / 'k.txt', 'k')
    out = tmp_path / 'out.tar'
    _run(src, out, before={link: link.unlink})
    got = _check(out, src, maybe={'l/link': ('sym', '../t.txt')})
    assert got['l/k.txt'] == ('file', b'k')


def test_s1_dangling_symlink_removed_by_filter(tmp_path):
    src = _src(tmp_path)
    dl = src / 'x' / 'dl'
    dl.parent.mkdir()
    os.symlink('nowhere', dl)
    _w(src / 'x' / 'k.txt', 'k')

    def ff(p):
        if p == PurePath('x/dl'):
            dl.unlink()
        return False

    out = tmp_path / 'out.tar'
    _run(src, out, ff)
    got = _check(out, src)
    assert 'x/dl' not in got


def test_s1_empty_dir_vanishes_while_being_added(tmp_path):
    src = _src(tmp_path)
    d = src / 'p' / 'emptyd'
    d.mkdir(parents=True)
    _w(src / 'p' / 'k.txt', 'k')
    out = tmp_path / 'out.tar'
    _run(src, out, before={d: d.rmdir})
    got = _check(out, src)
    assert 'p/emptyd' not in got


def test_s1_nonempty_dir_vanishes_after_its_entry(tmp_path):
    src = _src(tmp_path)
    busy = src / 'p' / 'busy'
    _w(busy / 'f1.txt', '1')
    _w(busy / 's' / 'f2.txt', '2')
    _w(src / 'p' / 'k.txt', 'k')
    _w(src / 'q.txt', 'q')
    out = tmp_path / 'out.tar'
    _run(src, out, after={busy: lambda: shutil.rmtree(busy)})
    got = _check(out, src, maybe={'p/busy': ('dir', None)})
    assert not any(n.startswith('p/busy/') for n in got)


def test_s1_nonempty_dir_removed_by_filter_deep(tmp_path):
    src = _src(tmp_path)
    gone = src / 'a' / 'b' / 'gone'
    _w(gone / 'x' / 'y.txt', 'y')
    _w(gone / 'z.txt', 'z')
    _w(src / 'a' / 'b' / 'k.txt', 'k')
    _w(src / 'a' / 'k2.txt', 'k2')

    def ff(p):
        if p == PurePath('a/b/gone'):
            shutil.rmtree(gone)
        return False

    out = tmp_path / 'out.tar'
    _run(src, out, ff)
    got = _check(out, src)
    assert not any(n.startswith('a/b/gone') for n in got)


def test_s1_dir_removed_before_its_first_child_is_looked_at(tmp_path):
    src = _src(tmp_path)
    gone = src / 'a' / 'gone'
    _w(gone / 'x' / 'y.txt', 'y')
    _w(gone / 'z.txt', 'z')
    (gone / 'w').mkdir()
    _w(src / 'a' / 'k.txt', 'k')
    _w(src / 'b' / 'm.txt', 'm')

    def ff(p):
        if p.parent == PurePath('a/gone') and gone.exists():
            shutil.rmtree(gone)
        return False

    out = tmp_path / 'out.tar'
    _run(src, out, ff)
    got = _check(out, src, maybe={'a/gone': ('dir', None)})
    assert not any(n.startswith('a/gone/') for n in got)


# ---------------- S2 ----------------

def test_s2_files_archived_before_dir_vanishes_stay(tmp_path):
    src = _src(tmp_path)
    sub = src / 'sub'
    contents = {}
    for i in range(5):
        name = 'f' + str(i) + '.txt'
        contents[name] = ('content-' + str(i)).encode()
        _w(sub / name, contents[name])
    _w(src / 'after' / 'z.txt', 'z')
    _w(src / 'top.txt', 't')
    seen = []

    def ff(p):
        if p.parent == PurePath('sub'):
            seen.append(p.name)
            if len(seen) == 2:
                shutil.rmtree(sub)
        return False

    out = tmp_path / 'out.tar'
    _run(src, out, ff)
    first = seen[0]
    got = _check(
        out,
        src,
        maybe={'sub': ('dir', None), 'sub/' + first: ('file', contents[first])},
    )
    assert got.get('sub/' + first) == ('file', contents[first])
    assert {n for n in got if n.startswith('sub/')} == {'sub/' + first}


def test_s2_everything_else_complete_after_dir_vanishes(tmp_path):
    src = _src(tmp_path)
    for i in range(8):
        _w(src / ('file' + str(i) + '.txt'), 'data' * (i + 1))
    for d in ('d1', 'd2', 'd3'):
        _w(src / d / 'n' / 'deep.txt', d)
        (src / d / 'empty').mkdir()
    os.symlink('file0.txt', src / 'ln1')
    os.symlink('missing', src / 'ln2')
    (src / 'emptytop').mkdir()
    vanish = src / 'vanish'
    _w(vanish / 'a.txt', 'a')
    _w(vanish / 'b' / 'c.txt', 'c')
    out = tmp_path / 'out.tar'
    _run(src, out, after={vanish: lambda: shutil.rmtree(vanish)})
    got = _check(out, src, maybe={'vanish': ('dir', None)})
    assert got['ln2'] == ('sym', 'missing')
    assert got['d3/empty'] == ('dir', None)


def test_s2_multiple_disappearances_in_one_call(tmp_path):
    src = _src(tmp_path)
    f = src / 'one' / 'f.txt'
    d = src / 'two' / 'd'
    l = src / 'three' / 'l'
    _w(f, 'f')
    _w(src / 'one' / 'k.txt', 'k1')
    _w(d / 'x.txt', 'x')
    _w(src / 'two' / 'k.txt', 'k2')
    _w(src / 'three' / 'k.txt', 'k3')
    os.symlink('k.txt', l)
    _w(src / 'four' / 'g.txt', 'g')

    def ff(p):
        if p == PurePath('three/l'):
            l.unlink()
        return False

    out = tmp_path / 'out.tar'
    _run(src, out, ff, before={f: f.unlink}, after={d: lambda: shutil.rmtree(d)})
    got = _check(out, src, maybe={'two/d': ('dir', None), 'one/f.txt': ('file', b'f')})
    assert 'three/l' not in got
    assert 'two/d/x.txt' not in got


def test_s2_large_file_intact_next_to_vanished_item(tmp_path):
    src = _src(tmp_path)
    big = bytes(range(256)) * 8192
    _w(src / 'big.bin', big)
    gone = src / 'gone.txt'
    _w(gone, 'g')
    _w(src / 'small.txt', 's')
    out = tmp_path / 'out.tar'
    _run(src, out, before={gone: gone.unlink})
    got = _check(out, src, maybe={'gone.txt': ('file', b'g')})
    assert got['big.bin'] == ('file', big)


def test_s2_same_tar_used_again_after_vanish(tmp_path):
    src1 = _src(tmp_path, 's1')
    src2 = _src(tmp_path, 's2')
    _w(src1 / 'a.txt', 'a')
    _w(src1 / 'gone.txt', 'g')
    _w(src2 / 'b' / 'c.txt', 'c')
    (src2 / 'e').mkdir()

    def ff(p):
        if p == PurePath('one/gone.txt'):
            (src1 / 'gone.txt').unlink()
        return False

    out = tmp_path / 'out.tar'
    with tarfile.open(out, 'w') as tar:
        atomic_contents_add(tar, src1, ff, arcname='one')
        atomic_contents_add(tar, src2, ff, arcname='two')
    exp = _tree(src1, 'one')
    exp.update(_tree(src2, 'two'))
    assert _entries(out) == exp


def test_s2_custom_arcname_with_vanish(tmp_path):
    src = _src(tmp_path)
    gone = src / 'x' / 'gone.txt'
    _w(gone, 'g')
    _w(src / 'x' / 'k.txt', 'k')
    (src / 'x' / 'e').mkdir()

    def ff(p):
        if p.name == 'gone.txt':
            gone.unlink()
        return False

    out = tmp_path / 'out.tar'
    _run(src, out, ff, arcname='backup/data')
    got = _check(out, src, arcname='backup/data')
    assert 'backup/data/x/gone.txt' not in got
    assert got['backup/data/x/k.txt'] == ('file', b'k')


# ---------------- S3 ----------------

def test_s3_permission_error_on_deep_file(tmp_path):
    src = _src(tmp_path)
    target = src / 'a' / 'b' / 'c' / 'f.txt'
    _w(target, 'f')
    _w(src / 'a' / 'k.txt', 'k')
    with pytest.raises(AddFileError) as ei:
        _run(src, tmp_path / 'out.tar', fail={target: lambda: PermissionError(errno.EACCES, 'Permission denied')})
    assert _key(ei.value.path) == _key(target)


def test_s3_io_error_on_file(tmp_path):
    src = _src(tmp_path)
    target = src / 'f.txt'
    _w(target, 'f')
    with pytest.raises(AddFileError) as ei:
        _run(src, tmp_path / 'out.tar', fail={target: lambda: OSError(errno.EIO, 'Input/output error')})
    assert _key(ei.value.path) == _key(target)


def test_s3_tar_error_on_file(tmp_path):
    src = _src(tmp_path)
    target = src / 'd' / 'f.txt'
    _w(target, 'f')
    with pytest.raises(AddFileError) as ei:
        _run(src, tmp_path / 'out.tar', fail={target: lambda: tarfile.TarError('broken')})
    assert _key(ei.value.path) == _key(target)


def test_s3_tar_error_on_symlink(tmp_path):
    src = _src(tmp_path)
    link = src / 'd' / 'ln'
    link.parent.mkdir()
    os.symlink('nowhere', link)
    with pytest.raises(AddFileError) as ei:
        _run(src, tmp_path / 'out.tar', fail={link: lambda: tarfile.TarError('broken')})
    assert _key(ei.value.path) == _key(link)


def test_s3_permission_error_on_deep_directory(tmp_path):
    src = _src(tmp_path)
    target = src / 'a' / 'b' / 'locked'
    _w(target / 'x.txt', 'x')
    _w(src / 'a' / 'k.txt', 'k')
    with pytest.raises(AddFileError) as ei:
        _run(src, tmp_path / 'out.tar', fail={target: lambda: PermissionError(errno.EACCES, 'Permission denied')})
    assert _key(ei.value.path) == _key(target)


def test_s3_io_error_on_directory_after_its_entry(tmp_path):
    src = _src(tmp_path)
    target = src / 'a' / 'd'
    _w(target / 'x.txt', 'x')
    with pytest.raises(AddFileError) as ei:
        _run(src, tmp_path / 'out.tar', after={target: _raise(OSError(errno.EIO, 'Input/output error'))})
    assert _key(ei.value.path) == _key(target)


def test_s3_error_on_origin_entry(tmp_path):
    src = _src(tmp_path)
    _w(src / 'f.txt', 'f')
    with pytest.raises(AddFileError) as ei:
        _run(src, tmp_path / 'out.tar', fail={src: lambda: PermissionError(errno.EACCES, 'Permission denied')})
    assert _key(ei.value.path) == _key(src)


def test_s3_error_still_raised_after_another_item_vanished(tmp_path):
    src = _src(tmp_path)
    _w(src / 'gone.txt', 'g')
    bad = src / 'z' / 'bad.txt'
    _w(bad, 'b')
    _w(src / 'k.txt', 'k')

    def ff(p):
        if p == PurePath('gone.txt'):
            (src / 'gone.txt').unlink()
        return False

    with pytest.raises(AddFileError) as ei:
        _run(src, tmp_path / 'out.tar', ff, fail={bad: lambda: PermissionError(errno.EACCES, 'Permission denied')})
    assert _key(ei.value.path) == _key(bad)


@pytest.mark.skipif(IS_ROOT, reason='root ignores file permissions')
def test_s3_unreadable_file_on_disk(tmp_path):
    src = _src(tmp_path)
    target = src / 'a' / 'secret.txt'
    _w(target, 's')
    target.chmod(0)
    try:
        with pytest.raises(AddFileError) as ei:
            _run(src, tmp_path / 'out.tar')
    finally:
        target.chmod(0o644)
    assert _key(ei.value.path) == _key(target)


@pytest.mark.skipif(IS_ROOT, reason='root ignores file permissions')
def test_s3_unreadable_directory_on_disk(tmp_path):
    src = _src(tmp_path)
    target = src / 'a' / 'locked'
    _w(target / 'x.txt', 'x')
    target.chmod(0)
    try:
        with pytest.raises(AddFileError) as ei:
            _run(src, tmp_path / 'out.tar')
    finally:
        target.chmod(0o755)
    assert _key(ei.value.path) == _key(target)


# ---------------- S4 ----------------

def test_s4_missing_origin_raises(tmp_path):
    missing = tmp_path / 'nope'
    with tarfile.open(tmp_path / 'out.tar', 'w') as tar:
        with pytest.raises(AddFileError) as ei:
            atomic_contents_add(tar, missing, _no_filter, arcname='.')
    assert _key(ei.value.path) == _key(missing)


def test_s4_missing_origin_with_custom_arcname(tmp_path):
    missing = tmp_path / 'gone'
    with tarfile.open(tmp_path / 'out.tar', 'w') as tar:
        with pytest.raises(AddFileError) as ei:
            atomic_contents_add(tar, missing, _no_filter, arcname='data')
    assert _key(ei.value.path) == _key(missing)


def test_s4_missing_origin_under_missing_parent(tmp_path):
    missing = tmp_path / 'no' / 'such' / 'dir'
    with tarfile.open(tmp_path / 'out.tar', 'w') as tar:
        with pytest.raises(AddFileError) as ei:
            atomic_contents_add(tar, missing, _no_filter)
    assert _key(ei.value.path) == _key(missing)


# ---------------- S5 ----------------

def test_s5_full_tree_exact(tmp_path):
    src = _src(tmp_path)
    _w(src / 'a.txt', 'A')
    (src / 'empty').mkdir()
    _w(src / 'd' / 'e' / 'f.txt', 'F')
    (src / 'd' / 'emptier').mkdir()
    os.symlink('missing-target', src / 'd' / 'dangling')
    os.symlink('d', src / 'linkdir')
    os.symlink('a.txt', src / 'linkfile')
    _w(src / 'skip.txt', 'S')
    _w(src / 'd' / 'skipdir' / 'x.txt', 'X')

    def ff(p):
        return p.name.startswith('skip')

    out = tmp_path / 'out.tar'
    _run(src, out, ff)
    assert _entries(out) == {
        '.': ('dir', None),
        'a.txt': ('file', b'A'),
        'empty': ('dir', None),
        'd': ('dir', None),
        'd/e': ('dir', None),
        'd/e/f.txt': ('file', b'F'),
        'd/emptier': ('dir', None),
        'd/dangling': ('sym', 'missing-target'),
        'linkdir': ('sym', 'd'),
        'linkfile': ('sym', 'a.txt'),
    }


def test_s5_dangling_symlink_at_depth_stored_as_link(tmp_path):
    src = _src(tmp_path)
    dl = src / 'a' / 'b' / 'dl'
    dl.parent.mkdir(parents=True)
    os.symlink('../../nowhere', dl)
    out = tmp_path / 'out.tar'
    with tarfile.open(out, 'w') as tar:
        atomic_contents_add(tar, src, _no_filter, arcname='.')
    assert _entries(out) == {
        '.': ('dir', None),
        'a': ('dir', None),
        'a/b': ('dir', None),
        'a/b/dl': ('sym', '../../nowhere'),
    }


def test_s5_symlink_to_directory_not_followed(tmp_path):
    src = _src(tmp_path)
    _w(src / 'real' / 'child.txt', 'c')
    os.symlink('real', src / 'ld')
    out = tmp_path / 'out.tar'
    _run(src, out)
    got = _entries(out)
    assert got == {
        '.': ('dir', None),
        'real': ('dir', None),
        'real/child.txt': ('file', b'c'),
        'ld': ('sym', 'real'),
    }


def test_s5_excluded_directory_not_descended(tmp_path):
    src = _src(tmp_path)
    _w(src / 'a' / 'skipme' / 'x.txt', 'x')
    _w(src / 'a' / 'skipme' / 'y' / 'z.txt', 'z')
    _w(src / 'a' / 'k.txt', 'k')

    def ff(p):
        return p == PurePath('a/skipme')

    out = tmp_path / 'out.tar'
    _run(src, out, ff)
    assert _entries(out) == {
        '.': ('dir', None),
        'a': ('dir', None),
        'a/k.txt': ('file', b'k'),
    }


def test_s5_origin_excluded_gives_empty_archive(tmp_path):
    src = _src(tmp_path)
    _w(src / 'a.txt', 'a')

    def ff(p):
        return p == PurePath('.')

    out = tmp_path / 'out.tar'
    _run(src, out, ff)
    assert _entries(out) == {}


def test_s5_empty_dirs_with_custom_arcname(tmp_path):
    src = _src(tmp_path)
    (src / 'e1').mkdir()
    (src / 'x' / 'e2').mkdir(parents=True)
    _w(src / 'x' / 'f.txt', 'f')
    out = tmp_path / 'out.tar'
    _run(src, out, arcname='backup')
    assert _entries(out) == {
        'backup': ('dir', None),
        'backup/e1': ('dir', None),
        'backup/x': ('dir', None),
        'backup/x/e2': ('dir', None),
        'backup/x/f.txt': ('file', b'f'),
    }
