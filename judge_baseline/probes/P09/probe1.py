import sys, tempfile, os, textwrap
import pytest

d = tempfile.mkdtemp()
p = os.path.join(d, "test_x.py")
with open(p, "w") as f:
    f.write(textwrap.dedent('''
    import logging

    def test_clear_when_empty_then_log(caplog):
        caplog.clear()
        logging.warning("a")
        assert caplog.get_records("call") == caplog.records
        assert len(caplog.get_records("call")) == 1

    def test_issue(caplog):
        def ok():
            assert caplog.get_records("call") == caplog.records
        ok()
        logging.warning("test")
        ok()
        caplog.clear()
        ok()
        assert caplog.get_records("call") == []
        logging.warning("again")
        ok()
        assert len(caplog.records) == 1

    def test_double_clear(caplog):
        logging.warning("a")
        caplog.clear()
        caplog.clear()
        logging.warning("b")
        assert caplog.get_records("call") == caplog.records
        assert [r.getMessage() for r in caplog.get_records("call")] == ["b"]
    '''))
sys.exit(pytest.main(["-q", "-p", "no:cacheprovider", p]))
