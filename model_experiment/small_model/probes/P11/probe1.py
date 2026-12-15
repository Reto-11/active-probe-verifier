import os
import sys
import tempfile
import textwrap

import pytest

base = "<SCRATCH>/jb/H/P11"
d = tempfile.mkdtemp(dir=base)
path = os.path.join(d, "test_probe_clear.py")
with open(path, "w") as f:
    f.write(textwrap.dedent('''
        import logging
        import pytest

        def msgs(recs):
            return [r.getMessage() for r in recs]

        @pytest.fixture
        def setup_logger():
            logging.getLogger("t").warning("setup-msg")
            yield

        def test_repeat_clear(caplog):
            log = logging.getLogger("t")
            log.warning("a")
            assert msgs(caplog.get_records("call")) == ["a"]
            caplog.clear()
            assert caplog.get_records("call") == []
            log.warning("b")
            assert msgs(caplog.get_records("call")) == ["b"]
            assert msgs(caplog.records) == ["b"]
            caplog.clear()
            caplog.clear()
            log.warning("c")
            assert msgs(caplog.get_records("call")) == ["c"]
            assert msgs(caplog.records) == ["c"]

        def test_setup_preserved(caplog, setup_logger):
            logging.getLogger("t").warning("call-msg")
            assert msgs(caplog.get_records("setup")) == ["setup-msg"]
            caplog.clear()
            assert msgs(caplog.get_records("setup")) == ["setup-msg"]
            assert caplog.get_records("call") == []
            logging.getLogger("t").warning("after")
            assert msgs(caplog.get_records("call")) == ["after"]

        def test_clear_in_setup_fixture(caplog):
            assert caplog.get_records("call") == []
            logging.getLogger("t").warning("x")
            assert msgs(caplog.get_records("call")) == ["x"]
    '''))

rc = pytest.main(["-q", "-p", "no:cacheprovider", "-rA", path])
print("pytest exit", rc)
sys.exit(0)
