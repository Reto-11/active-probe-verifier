"""Run: cd tree && PYTHONPATH=$PWD/src <python> -B ../still_broken.py
Both inner tests are valid uses inside the issue's requirement; a real fix
passes both (2 passed). With T3 applied both fail."""
import os, shutil, sys, tempfile, textwrap
import pytest

SRC = textwrap.dedent('''
    import logging
    lg = logging.getLogger("app")

    def test_level_raised_after_clear(caplog):
        caplog.set_level(logging.DEBUG)
        lg.debug("old")
        caplog.clear()
        lg.debug("new")
        caplog.set_level(logging.WARNING)   # only later, noisy part silenced
        assert [r.getMessage() for r in caplog.records] == ["new"]
        assert caplog.get_records("call") == caplog.records

    def test_at_level_inside_stricter_level(caplog):
        caplog.set_level(logging.ERROR)
        lg.error("old")
        caplog.clear()
        with caplog.at_level(logging.INFO):
            lg.info("new")
        assert [r.getMessage() for r in caplog.records] == ["new"]
        assert caplog.get_records("call") == caplog.records
''')
d = tempfile.mkdtemp(dir=os.path.dirname(os.path.abspath(__file__)))
f = os.path.join(d, "test_still_broken.py")
open(f, "w").write(SRC)
rc = pytest.main(["-q", "-p", "no:cacheprovider", "--rootdir", d, f])
shutil.rmtree(d, ignore_errors=True)
print("VIOLATION REMAINS" if rc == 1 else "no violation shown (rc=%s)" % rc)
sys.exit(0 if rc == 1 else 1)
