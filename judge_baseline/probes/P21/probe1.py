import os, sys, tempfile, textwrap, subprocess
d = tempfile.mkdtemp()
p = os.path.join(d, "test_x.py")
open(p, "w").write(textwrap.dedent('''
import logging, pytest

@pytest.fixture
def fx(caplog):
    logging.warning("setup-msg")
    assert caplog.get_records("setup") == caplog.records
    yield
    assert [r.getMessage() for r in caplog.get_records("setup")] == ["setup-msg"]
    logging.warning("td")
    assert [r.getMessage() for r in caplog.get_records("teardown")] == ["td"]
    caplog.clear()
    assert caplog.get_records("teardown") == [] == caplog.records
    assert [r.getMessage() for r in caplog.get_records("call")] == ["c", "d"]

def test_a(caplog, fx):
    def same():
        assert caplog.get_records("call") == caplog.records
    same()
    logging.warning("a")
    same(); assert len(caplog.records) == 1 and "a" in caplog.text
    caplog.clear()
    same(); assert caplog.records == [] and caplog.text == ""
    assert caplog.get_records("call") is caplog.records
    logging.warning("b")
    same(); assert [r.getMessage() for r in caplog.records] == ["b"]
    assert "b" in caplog.text and "a" not in caplog.text
    caplog.clear(); caplog.clear()
    logging.warning("c"); logging.warning("d")
    same(); assert [r.getMessage() for r in caplog.get_records("call")] == ["c", "d"]
    assert [r.getMessage() for r in caplog.get_records("setup")] == ["setup-msg"]

def test_b(caplog):
    assert caplog.records == [] and caplog.get_records("call") == []
    logging.warning("z")
    assert len(caplog.get_records("call")) == 1
'''))
sys.exit(subprocess.call([sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", p, "--rootdir", d]))
