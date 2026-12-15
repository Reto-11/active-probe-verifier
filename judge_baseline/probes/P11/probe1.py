import logging, sys, tempfile, os, textwrap
import pytest

src = textwrap.dedent('''
import logging, pytest
log = logging.getLogger("x")

@pytest.fixture
def fx(caplog):
    log.warning("s1")
    assert caplog.get_records("setup") == caplog.records and len(caplog.records) == 1
    caplog.clear()
    assert caplog.get_records("setup") == [] == caplog.records
    log.warning("s2")
    assert [r.message for r in caplog.get_records("setup")] == ["s2"]
    yield
    log.warning("t1")
    caplog.clear()
    caplog.clear()
    log.warning("t2")
    assert [r.message for r in caplog.get_records("teardown")] == ["t2"]
    assert caplog.get_records("teardown") is caplog.records
    assert [r.message for r in caplog.get_records("setup")] == ["s2"]
    assert [r.message for r in caplog.get_records("call")] == ["c3"]

def test_a(caplog, fx):
    def same():
        assert caplog.get_records("call") == caplog.records
        assert caplog.get_records("call") is caplog.records
    same()
    log.warning("c1")
    same(); assert len(caplog.records) == 1
    caplog.clear()
    same(); assert caplog.records == [] and caplog.text == ""
    log.warning("c2")
    same(); assert [r.message for r in caplog.records] == ["c2"]
    caplog.clear(); caplog.clear()
    same(); assert caplog.records == []
    log.warning("c3")
    same(); assert [r.message for r in caplog.get_records("call")] == ["c3"]
    assert [r.message for r in caplog.get_records("setup")] == ["s2"]
    assert "c3" in caplog.text and "c2" not in caplog.text

def test_b(caplog):
    assert caplog.records == [] and caplog.get_records("call") == []
    with caplog.at_level(logging.INFO):
        log.info("i1")
    caplog.clear()
    log.warning("w")
    assert [r.message for r in caplog.get_records("call")] == ["w"]
''')
d = tempfile.mkdtemp()
p = os.path.join(d, "test_probe.py")
open(p, "w").write(src)
sys.exit(pytest.main(["-q", "-p", "no:cacheprovider", "--rootdir", d, p]))
