from cloakbrowser.download import clear_cache


def test_clear_cache_keeps_license_key(tmp_path, monkeypatch):
    monkeypatch.setenv('CLOAKBROWSER_CACHE_DIR', str(tmp_path))
    build = tmp_path / 'chromium-145'
    build.mkdir()
    (build / 'chrome').write_bytes(b'binary')
    (tmp_path / 'license.key').write_text('cb_test')

    clear_cache()

    assert not build.exists()
    assert (tmp_path / 'license.key').read_text() == 'cb_test'
