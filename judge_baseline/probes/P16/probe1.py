import subprocess, sys, tempfile, os, textwrap
d = tempfile.mkdtemp()
p = os.path.join(d, "test_x.py")
open(p, "w").write(textwrap.dedent('''
import logging, pytest

@pytest.fixture
def fx(caplog):
    logging.warning("setup-msg")
    yield
    assert [r.message for r in caplog.get_records("setup")] == ["setup-msg"]

def test_a(fx, caplog):
    def same():
        assert caplog.get_records("call") == caplog.records
    same()
    logging.warning("one")
    same(); assert len(caplog.records) == 1
    caplog.clear()
    same(); assert caplog.records == [] and caplog.text == ""
    logging.warning("two"); logging.warning("three")
    same(); assert [r.message for r in caplog.records] == ["two", "three"]
    assert "two" in caplog.text and "one" not in caplog.text
    caplog.clear(); same()
    logging.warning("four"); same()
    assert [r.message for r in caplog.get_records("call")] == ["four"]
    assert [r.message for r in caplog.get_records("setup")] == ["setup-msg"]

def test_b(caplog):
    assert caplog.records == [] and caplog.get_records("call") == []
'''))
sys.exit(subprocess.call([sys.executable, "-B", "-m", "pytest", p, "-q", "-p", "no:cacheprovider", "--rootdir", d]))
