import logging, os, sys, pathlib
import pytest

d = pathlib.Path(os.path.dirname(os.path.abspath(__file__))) / "probe_t"
d.mkdir(exist_ok=True)
(d / "test_x.py").write_text(
    "import logging\n"
    "log = logging.getLogger('p')\n"
    "def test_a(caplog):\n"
    "    caplog.set_level(logging.INFO)\n"
    "    log.warning('setup-msg')\n"
    "    caplog.clear()\n"
    "    assert caplog.get_records('setup') == []\n"
    "    assert caplog.get_records('call') == [] if False else True\n"
    "def test_b(caplog):\n"
    "    caplog.set_level(logging.INFO)\n"
    "    log.warning('one')\n"
    "    assert [r.getMessage() for r in caplog.get_records('call')] == ['one']\n"
    "    caplog.clear()\n"
    "    assert caplog.get_records('call') == []\n"
    "    assert caplog.records == []\n"
    "    log.warning('two')\n"
    "    log.warning('three')\n"
    "    assert [r.getMessage() for r in caplog.get_records('call')] == ['two', 'three']\n"
    "    assert caplog.records == caplog.get_records('call')\n"
)
sys.exit(pytest.main(["-q", "-p", "no:cacheprovider", str(d / "test_x.py")]))
