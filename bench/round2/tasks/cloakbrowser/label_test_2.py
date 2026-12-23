import os
from pathlib import Path

import pytest

from cloakbrowser.download import clear_cache


def _snap(root):
    root = Path(root)
    out = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        for name in list(dirnames) + list(filenames):
            p = Path(dirpath) / name
            rel = p.relative_to(root).as_posix()
            if p.is_symlink():
                out[rel] = ('link', os.readlink(p))
            elif p.is_dir():
                out[rel] = ('dir',)
            else:
                out[rel] = ('file', p.read_bytes())
    return out


@pytest.fixture
def cache(tmp_path, monkeypatch):
    c = tmp_path / 'cache'
    c.mkdir()
    monkeypatch.setenv('CLOAKBROWSER_CACHE_DIR', str(c))
    return c


def _make_build(path, depth=2):
    path.mkdir()
    (path / 'chrome').write_bytes(b'\x7fELF binary')
    sub = path
    for i in range(depth):
        sub = sub / ('lib%d' % i)
        sub.mkdir()
        (sub / ('f%d.so' % i)).write_bytes(b'x' * (i + 1))
    return path


def _make_user_stuff(cache):
    (cache / 'license.key').write_text('cb_secret_key')
    geo = cache / 'geoip'
    geo.mkdir()
    (geo / 'GeoLite2-City.mmdb').write_bytes(b'\x00\x01geoip-data')
    (cache / '.welcome_shown').write_text('1700000000')
    (cache / 'latest_pro_version_linux-x64').write_text('145.0.7632.159.7')
    hidden = cache / '.hidden_dir'
    hidden.mkdir()
    (hidden / 'note.txt').write_text('keep me')
    (cache / 'empty_dir').mkdir()


def _top_names(cache):
    return sorted(p.name for p in cache.iterdir())


def test_s1_single_build_with_nested_contents_removed(cache):
    b = _make_build(cache / 'chromium-145.0.7632.159.7', depth=4)
    clear_cache()
    assert not b.exists()


def test_s1_many_builds_with_various_suffixes_all_removed(cache):
    names = [
        'chromium-145.0.7632.159.7',
        'chromium-146.0.0.1',
        'chromium-',
        'chromium-145.partial-0123abcd',
        'chromium-145.stale-deadbeef',
        'chromium-with space',
        'chromium-\u00fc\u00f1i',
        'chromium-.hidden-ish',
    ]
    for n in names:
        _make_build(cache / n)
    clear_cache()
    for n in names:
        assert not (cache / n).exists(), n
    assert _top_names(cache) == []


def test_s1_incomplete_and_empty_builds_removed(cache):
    empty = cache / 'chromium-145'
    empty.mkdir()
    partial = cache / 'chromium-146'
    partial.mkdir()
    (partial / 'locales').mkdir()
    (partial / 'locales' / 'en-US.pak').write_bytes(b'pak')
    clear_cache()
    assert not empty.exists()
    assert not partial.exists()


def test_s1_large_build_removed(cache):
    b = cache / 'chromium-145'
    b.mkdir()
    for i in range(20):
        d = b / ('d%d' % i)
        d.mkdir()
        for j in range(10):
            (d / ('f%d' % j)).write_bytes(b'data')
    clear_cache()
    assert not b.exists()


def test_s1_build_containing_hidden_files_removed(cache):
    b = _make_build(cache / 'chromium-145')
    (b / '.hidden').write_text('x')
    (b / '.hdir').mkdir()
    (b / '.hdir' / 'y').write_text('y')
    clear_cache()
    assert not b.exists()


def test_s1_s2_builds_removed_alongside_user_files(cache):
    _make_user_stuff(cache)
    before = _snap(cache)
    _make_build(cache / 'chromium-145.0.7632.159.7')
    _make_build(cache / 'chromium-146.0.1')
    clear_cache()
    assert not (cache / 'chromium-145.0.7632.159.7').exists()
    assert not (cache / 'chromium-146.0.1').exists()
    assert _snap(cache) == before


def test_s2_license_key_and_geoip_kept(cache):
    _make_build(cache / 'chromium-145')
    (cache / 'license.key').write_text('cb_example')
    (cache / 'geoip').mkdir()
    (cache / 'geoip' / 'GeoLite2-City.mmdb').write_bytes(b'mmdb')
    clear_cache()
    assert (cache / 'license.key').read_text() == 'cb_example'
    assert (cache / 'geoip' / 'GeoLite2-City.mmdb').read_bytes() == b'mmdb'


def test_s2_non_build_directory_names_kept(cache):
    for n in ['chromium', 'chromium145', 'chromium_145', 'xchromium-145',
              '.chromium-145', ' chromium-145', 'chrome-145', 'geoip']:
        d = cache / n
        d.mkdir()
        (d / 'inner.txt').write_text(n)
    before = _snap(cache)
    _make_build(cache / 'chromium-145')
    clear_cache()
    assert _snap(cache) == before


def test_s2_nested_build_named_dirs_inside_non_build_kept(cache):
    other = cache / 'other'
    other.mkdir()
    _make_build(other / 'chromium-145')
    deeper = other / 'a' / 'b'
    deeper.mkdir(parents=True)
    _make_build(deeper / 'chromium-146')
    (deeper / 'chromium-147').write_text('file')
    before = _snap(cache)
    _make_build(cache / 'chromium-148')
    clear_cache()
    assert _snap(cache) == before
    assert (other / 'chromium-145' / 'chrome').exists()


def test_s2_hidden_and_empty_entries_kept(cache):
    (cache / '.welcome_shown').write_text('123')
    (cache / '.cfg').mkdir()
    (cache / '.cfg' / '.inner').write_text('z')
    (cache / 'emptydir').mkdir()
    (cache / 'emptyfile').write_bytes(b'')
    before = _snap(cache)
    _make_build(cache / 'chromium-1')
    clear_cache()
    assert _snap(cache) == before


def test_s2_only_user_files_no_builds_kept(cache):
    _make_user_stuff(cache)
    before = _snap(cache)
    clear_cache()
    assert _snap(cache) == before


def test_s2_symlink_inside_build_target_outside_untouched(cache, tmp_path):
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'precious.txt').write_text('precious')
    (cache / 'license.key').write_text('cb_key')
    b = _make_build(cache / 'chromium-145')
    os.symlink(str(outside), str(b / 'dirlink'))
    os.symlink(str(cache / 'license.key'), str(b / 'filelink'))
    clear_cache()
    assert not b.exists()
    assert (outside / 'precious.txt').read_text() == 'precious'
    assert (cache / 'license.key').read_text() == 'cb_key'


def test_s2_non_build_symlink_and_its_target_kept(cache, tmp_path):
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'data').write_text('d')
    os.symlink(str(outside), str(cache / 'geoip-link'))
    before = _snap(cache)
    before_out = _snap(outside)
    _make_build(cache / 'chromium-145')
    clear_cache()
    assert _snap(cache) == before
    assert _snap(outside) == before_out


def test_s3_regular_file_with_build_prefix_kept(cache):
    (cache / 'chromium-145').write_bytes(b'not a build')
    (cache / 'chromium-145.tar.gz').write_bytes(b'archive')
    clear_cache()
    assert (cache / 'chromium-145').read_bytes() == b'not a build'
    assert (cache / 'chromium-145.tar.gz').read_bytes() == b'archive'


def test_s3_file_does_not_block_builds_sorted_before(cache):
    (cache / 'chromium-1').write_text('file first')
    _make_build(cache / 'chromium-2')
    _make_build(cache / 'chromium-3')
    clear_cache()
    assert (cache / 'chromium-1').read_text() == 'file first'
    assert not (cache / 'chromium-2').exists()
    assert not (cache / 'chromium-3').exists()


def test_s3_file_does_not_block_builds_sorted_around(cache):
    _make_build(cache / 'chromium-0')
    (cache / 'chromium-5').write_text('mid')
    (cache / 'chromium-').write_text('empty suffix file')
    _make_build(cache / 'chromium-9')
    (cache / 'license.key').write_text('cb_k')
    clear_cache()
    assert _top_names(cache) == ['chromium-', 'chromium-5', 'license.key']
    assert (cache / 'chromium-5').read_text() == 'mid'
    assert (cache / 'chromium-').read_text() == 'empty suffix file'


def test_s3_only_prefixed_files_no_builds_unchanged(cache):
    (cache / 'chromium-145').write_text('a')
    (cache / 'chromium-146.zip').write_bytes(b'b')
    before = _snap(cache)
    clear_cache()
    assert _snap(cache) == before


def test_s4_cache_dir_kept_when_empty_after(cache):
    ino = cache.stat().st_ino
    _make_build(cache / 'chromium-145')
    clear_cache()
    assert cache.is_dir()
    assert list(cache.iterdir()) == []
    assert cache.stat().st_ino == ino


def test_s4_cache_dir_same_directory_with_other_content(cache):
    _make_user_stuff(cache)
    ino = cache.stat().st_ino
    _make_build(cache / 'chromium-145')
    clear_cache()
    assert cache.is_dir()
    assert cache.stat().st_ino == ino


def test_s4_s1_repeated_call_after_clearing(cache):
    _make_user_stuff(cache)
    before = _snap(cache)
    _make_build(cache / 'chromium-145')
    clear_cache()
    clear_cache()
    assert cache.is_dir()
    assert _snap(cache) == before


def test_s1_new_build_after_clear_is_cleared_again(cache):
    _make_build(cache / 'chromium-145')
    clear_cache()
    _make_build(cache / 'chromium-145')
    _make_build(cache / 'chromium-146')
    clear_cache()
    assert _top_names(cache) == []
    assert cache.is_dir()


def test_s5_empty_cache_dir_noop(cache):
    ino = cache.stat().st_ino
    clear_cache()
    assert cache.is_dir()
    assert list(cache.iterdir()) == []
    assert cache.stat().st_ino == ino


def test_s5_missing_cache_dir_not_created(tmp_path, monkeypatch):
    c = tmp_path / 'nope'
    monkeypatch.setenv('CLOAKBROWSER_CACHE_DIR', str(c))
    clear_cache()
    assert not c.exists()
    assert list(tmp_path.iterdir()) == []


def test_s5_missing_nested_cache_dir_no_parents_created(tmp_path, monkeypatch):
    c = tmp_path / 'a' / 'b' / 'cache'
    monkeypatch.setenv('CLOAKBROWSER_CACHE_DIR', str(c))
    clear_cache()
    clear_cache()
    assert not (tmp_path / 'a').exists()


def test_s5_no_builds_with_user_files_unchanged_repeated(cache):
    _make_user_stuff(cache)
    (cache / 'chromium-x').write_text('file')
    before = _snap(cache)
    ino = cache.stat().st_ino
    clear_cache()
    clear_cache()
    assert _snap(cache) == before
    assert cache.stat().st_ino == ino
