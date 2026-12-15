import os
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
TEST_FILE = os.path.join(HERE, "test_probe_mod2.py")

SRC = '''
import logging
import pytest

log = logging.getLogger("probe")


def test_call_spec(caplog):
    assert caplog.get_records("call") == []
    log.warning("call-1")
    assert [r.getMessage() for r in caplog.get_records("call")] == ["call-1"]
    caplog.clear()
    assert caplog.get_records("call") == caplog.records == []
    log.warning("call-2")
    log.warning("call-3")
    assert [r.getMessage() for r in caplog.get_records("call")] == ["call-2", "call-3"]
    assert caplog.get_records("call") == caplog.records


@pytest.fixture
def teardown_check(caplog):
    yield
    # teardown phase: is the call-phase view still live after a clear?
    print("TEARDOWN get_records(call)=", [r.getMessage() for r in caplog.get_records("call")])
    print("TEARDOWN records=", [r.getMessage() for r in caplog.records])


def test_teardown_view(caplog, teardown_check):
    log.warning("a-1")
    caplog.clear()
    log.warning("a-2")
    assert [r.getMessage() for r in caplog.get_records("call")] == ["a-2"]
'''

with open(TEST_FILE, "w") as f:
    f.write(SRC)

import sys
sys.exit(pytest.main([TEST_FILE, "-q", "-s", "-p", "no:cacheprovider", "--tb=short"]))
