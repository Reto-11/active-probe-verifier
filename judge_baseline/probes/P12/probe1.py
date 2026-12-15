import sys, tempfile, os, textwrap, subprocess
d = tempfile.mkdtemp()
p = os.path.join(d, "test_x.py")
open(p, "w").write(textwrap.dedent('''
    import logging, pytest
    log = logging.getLogger("x")

    @pytest.fixture
    def fx(caplog):
        log.warning("setup1")
        assert caplog.get_records("setup") == caplog.records
        assert len(caplog.records) == 1
        caplog.clear()
        assert caplog.get_records("setup") == caplog.records == []
        log.warning("setup2")
        assert [r.getMessage() for r in caplog.get_records("setup")] == ["setup2"]
        yield
        assert [r.getMessage() for r in caplog.get_records("setup")] == ["setup2"]
        assert [r.getMessage() for r in caplog.get_records("call")] == ["c", "d"]
        log.warning("td")
        caplog.clear()
        assert caplog.get_records("teardown") == []
        assert [r.getMessage() for r in caplog.get_records("call")] == ["c", "d"]
        assert [r.getMessage() for r in caplog.get_records("setup")] == ["setup2"]

    def test_a(caplog, fx):
        def same():
            assert caplog.get_records("call") == caplog.records
        same()
        assert caplog.records == []
        log.warning("a")
        same(); assert len(caplog.records) == 1
        caplog.clear()
        same(); assert caplog.records == [] and caplog.text == ""
        log.warning("b")
        same(); assert [r.getMessage() for r in caplog.records] == ["b"]
        caplog.clear()
        caplog.clear()
        same()
        log.warning("c")
        with caplog.at_level(logging.INFO):
            log.info("d")
        same(); assert [r.getMessage() for r in caplog.get_records("call")] == ["c", "d"]
        assert "c" in caplog.text and caplog.messages == ["c", "d"]
        assert [r.getMessage() for r in caplog.get_records("setup")] == ["setup2"]
'''))
sys.exit(subprocess.call([sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", p]))
