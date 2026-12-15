import subprocess, sys, tempfile, os, textwrap

src = textwrap.dedent('''
    import logging
    import pytest
    logger = logging.getLogger("x")

    def test_basic(caplog):
        assert caplog.get_records("call") == caplog.records == []
        logger.warning("a")
        assert caplog.get_records("call") == caplog.records
        assert len(caplog.records) == 1
        caplog.clear()
        assert caplog.get_records("call") == caplog.records == []
        logger.warning("b")
        assert caplog.get_records("call") == caplog.records
        assert [r.getMessage() for r in caplog.get_records("call")] == ["b"]

    def test_level_change(caplog):
        caplog.set_level(logging.WARNING)
        logger.warning("a")
        caplog.clear()
        with caplog.at_level(logging.INFO):
            logger.info("b")
        print("HL", caplog.handler.level)
        assert [r.getMessage() for r in caplog.records] == ["b"]
        assert caplog.get_records("call") == caplog.records

    def test_level_change2(caplog):
        logger.warning("a")
        caplog.clear()
        caplog.set_level(logging.INFO)
        logger.info("b")
        caplog.set_level(logging.ERROR)
        assert [r.getMessage() for r in caplog.records] == ["b"]
        assert caplog.get_records("call") == caplog.records

    @pytest.fixture
    def fx(caplog):
        yield
        recs = caplog.get_records("call")
        assert [r.getMessage() for r in recs] == ["b"], recs

    def test_teardown_view(caplog, fx):
        logger.warning("a")
        caplog.clear()
        logger.warning("b")
''')
d = tempfile.mkdtemp()
p = os.path.join(d, "test_probe.py")
open(p, "w").write(src)
r = subprocess.run([sys.executable, "-B", "-m", "pytest", p, "-q", "-p", "no:cacheprovider", "--rootdir", d], capture_output=True, text=True)
print(r.stdout[-6000:])
print(r.stderr[-2000:])
