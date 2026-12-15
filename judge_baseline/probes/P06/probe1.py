import os, sys, tempfile, textwrap, subprocess
d = tempfile.mkdtemp()
p = os.path.join(d, "test_x.py")
open(p, "w").write(textwrap.dedent('''
    import logging, pytest
    log = logging.getLogger("x")

    @pytest.fixture
    def fx(caplog):
        log.warning("setup-msg")
        yield
        assert [r.message for r in caplog.get_records("setup")] == ["setup-msg"]
        assert [r.message for r in caplog.get_records("call")] == ["c", "d"]

    def test_a(caplog, fx):
        def ok():
            assert caplog.get_records("call") == caplog.records
        ok()
        log.warning("a"); ok()
        assert len(caplog.records) == 1
        caplog.clear(); ok()
        assert caplog.records == [] and caplog.get_records("call") == [] and caplog.text == ""
        log.warning("c"); ok()
        assert [r.message for r in caplog.get_records("call")] == ["c"]
        assert "c" in caplog.text and "a" not in caplog.text
        caplog.clear(); caplog.clear(); ok()
        log.warning("c"); log.warning("d"); ok()
        assert [r.message for r in caplog.get_records("setup")] == ["setup-msg"]

    def test_b(caplog):
        assert caplog.records == [] and caplog.get_records("call") == []
        with caplog.at_level(logging.INFO):
            log.info("i")
        caplog.clear()
        log.warning("z")
        assert [r.message for r in caplog.get_records("call")] == ["z"] == [r.message for r in caplog.records]
'''))
sys.exit(subprocess.call([sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", p]))
