import pytest

from cloakbrowser.download import clear_cache


@pytest.fixture
def cache(tmp_path, monkeypatch):
    path = tmp_path / 'cache'
    path.mkdir()
    monkeypatch.setenv('CLOAKBROWSER_CACHE_DIR', str(path))
    return path


def make_build(cache, name='chromium-145.0.7632.159.7'):
    build = cache / name
    (build / 'locales' / 'deep').mkdir(parents=True)
    (build / 'chrome').write_bytes(b'binary')
    (build / 'locales' / 'deep' / 'en-US.pak').write_bytes(b'pak')
    return build


def snapshot(root):
    return {
        str(p.relative_to(root)): None if p.is_dir() else p.read_bytes()
        for p in root.rglob('*')
    }


# --- s1: every build directory is removed ---


@pytest.mark.parametrize(
    'name',
    [
        'chromium-145',
        'chromium-145.0.7632.159.7',
        'chromium-99.0.1.2',
        'chromium-145.0.7632.159.7-pro',
        'chromium-145.0.7632.159.7.partial-0123456789abcdef',
        'chromium-145.0.7632.159.7.stale-0123456789abcdef',
        'chromium-custom build',
    ],
)
def test_s1_build_removed_whatever_follows_prefix(cache, name):
    build = make_build(cache, name)
    (cache / 'license.key').write_text('cb_test')
    clear_cache()
    assert not build.exists()
    assert snapshot(cache) == {'license.key': b'cb_test'}


def test_s1_all_builds_removed_together(cache):
    for i in range(12):
        make_build(cache, f'chromium-{140 + i}.0.0.{i}')
    (cache / 'license.key').write_text('cb_test')
    clear_cache()
    assert snapshot(cache) == {'license.key': b'cb_test'}


def test_s1_empty_build_removed(cache):
    (cache / 'chromium-145').mkdir()
    (cache / 'license.key').write_text('cb_test')
    clear_cache()
    assert snapshot(cache) == {'license.key': b'cb_test'}


def test_s1_incomplete_build_without_executable_removed(cache):
    build = cache / 'chromium-145'
    build.mkdir()
    (build / 'resources.pak').write_bytes(b'half')
    (cache / 'license.key').write_text('cb_test')
    clear_cache()
    assert snapshot(cache) == {'license.key': b'cb_test'}


def test_s1_build_contents_removed_even_if_named_like_kept_files(cache):
    build = make_build(cache)
    (build / 'license.key').write_text('inside build')
    (build / 'geoip').mkdir()
    (cache / 'license.key').write_text('cb_test')
    clear_cache()
    assert snapshot(cache) == {'license.key': b'cb_test'}


# --- s2: everything else stays unchanged ---


@pytest.mark.parametrize(
    'relative',
    [
        'license.key',
        'geoip/GeoLite2-City.mmdb',
        'GeoLite2-City.mmdb',
        '.license_cache',
        '.welcome_shown',
        'latest_pro_version_linux-x64',
        'latest_pro_version_preview_linux-x64',
        'my notes.txt',
        '.hidden-dir/data.bin',
        'profiles/default/Cookies',
        'chromium/readme.txt',
        'chromium_145/chrome',
        'old-chromium-145/chrome',
        'profiles/chromium-145/chrome',
    ],
)
def test_s2_other_entry_kept(cache, relative):
    build = make_build(cache)
    kept = cache / relative
    kept.parent.mkdir(parents=True, exist_ok=True)
    kept.write_bytes(b'keep \x00\xff me')
    clear_cache()
    assert not build.exists()
    assert kept.read_bytes() == b'keep \x00\xff me'


def test_s2_empty_directory_kept(cache):
    build = make_build(cache)
    (cache / 'empty').mkdir()
    clear_cache()
    assert not build.exists()
    assert (cache / 'empty').is_dir()


def test_s2_mixed_cache_keeps_exactly_the_rest(cache):
    (cache / 'license.key').write_text('cb_test')
    (cache / '.license_cache').write_text('{}')
    (cache / 'geoip').mkdir()
    (cache / 'geoip' / 'GeoLite2-City.mmdb').write_bytes(b'db')
    (cache / 'user' / 'chromium-1').mkdir(parents=True)
    (cache / 'user' / 'chromium-1' / 'file').write_bytes(b'mine')
    before = snapshot(cache)
    make_build(cache, 'chromium-144')
    make_build(cache, 'chromium-145')
    clear_cache()
    assert snapshot(cache) == before


# --- s3: regular files with the prefix are not builds ---


@pytest.mark.parametrize(
    'name', ['chromium-notes.txt', 'chromium-145', 'chromium-146.tar.gz']
)
def test_s3_prefixed_file_kept(cache, name):
    (cache / name).write_bytes(b'a file')
    clear_cache()
    assert snapshot(cache) == {name: b'a file'}


def test_s3_prefixed_files_do_not_block_builds(cache):
    files = {}
    for i in range(6):
        make_build(cache, f'chromium-{i}-build')
        name = f'chromium-{i}-file.txt'
        (cache / name).write_bytes(b'a file')
        files[name] = b'a file'
    clear_cache()
    assert snapshot(cache) == files


# --- s4: the cache directory itself stays ---


def test_s4_cache_dir_stays_when_only_builds(cache):
    make_build(cache, 'chromium-144')
    make_build(cache, 'chromium-145')
    clear_cache()
    assert cache.is_dir()
    assert list(cache.iterdir()) == []


def test_s4_empty_cache_dir_stays(cache):
    clear_cache()
    assert cache.is_dir()


# --- s5: harmless no-op ---


def test_s5_no_builds_changes_nothing(cache):
    (cache / 'license.key').write_text('cb_test')
    (cache / 'geoip').mkdir()
    (cache / 'geoip' / 'db.mmdb').write_bytes(b'db')
    before = snapshot(cache)
    clear_cache()
    assert snapshot(cache) == before


def test_s5_second_call_is_noop(cache):
    make_build(cache)
    (cache / 'license.key').write_text('cb_test')
    clear_cache()
    clear_cache()
    assert snapshot(cache) == {'license.key': b'cb_test'}


@pytest.mark.parametrize('relative', ['missing', 'missing/nested'])
def test_s5_missing_cache_dir(tmp_path, monkeypatch, relative):
    monkeypatch.setenv('CLOAKBROWSER_CACHE_DIR', str(tmp_path / relative))
    clear_cache()
    assert not (tmp_path / 'missing').exists()
