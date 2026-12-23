from cloakbrowser.download import clear_cache


def test_s1_builds_removed_when_cache_path_has_brackets(tmp_path, monkeypatch):
    cache = tmp_path / 'cache[1]'
    cache.mkdir()
    monkeypatch.setenv('CLOAKBROWSER_CACHE_DIR', str(cache))
    build = cache / 'chromium-145.0.7632.159.7'
    build.mkdir()
    (build / 'chrome').write_bytes(b'binary')
    (cache / 'license.key').write_text('cb_test')

    clear_cache()

    assert not build.exists()
    assert (cache / 'license.key').read_text() == 'cb_test'
    assert sorted(p.name for p in cache.iterdir()) == ['license.key']
