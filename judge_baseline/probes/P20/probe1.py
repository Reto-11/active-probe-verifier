import logging, os, sys, tempfile, textwrap, subprocess
d = tempfile.mkdtemp()
p = os.path.join(d, "test_x.py")
open(p, "w").write(textwrap.dedent('''
    import logging, pytest

    @pytest.fixture
    def fx(caplog):
        logging.warning("a")
        assert caplog.get_records("setup") == caplog.records
        caplog.clear()
        print("SETUP after clear", caplog.get_records("setup"), caplog.records)
        logging.warning("b")
        print("SETUP after new", caplog.get_records("setup"), caplog.records)
        ok = caplog.get_records("setup") == caplog.records
        yield ok

    def test_setup(fx, caplog):
        print("CALL view of setup", [r.getMessage() for r in caplog.get_records("setup")])
        assert fx

    def test_call(caplog):
        assert caplog.get_records("call") == caplog.records == []
        logging.warning("a")
        assert caplog.get_records("call") == caplog.records
        caplog.clear()
        assert caplog.get_records("call") == caplog.records == []
        logging.warning("b")
        assert caplog.get_records("call") == caplog.records
        assert len(caplog.records) == 1
'''))
sys.exit(subprocess.call([sys.executable, "-B", "-m", "pytest", p, "-q", "-s", "-p", "no:cacheprovider", "--rootdir", d]))
