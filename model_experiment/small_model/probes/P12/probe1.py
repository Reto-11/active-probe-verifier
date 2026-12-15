import logging


def test_clear_consistency(caplog):
    log = logging.getLogger("probe")
    log.warning("a")
    assert [r.getMessage() for r in caplog.get_records("call")] == ["a"]
    assert caplog.get_records("call") == caplog.records
    caplog.clear()
    assert caplog.records == []
    assert caplog.get_records("call") == []
    log.warning("b")
    assert [r.getMessage() for r in caplog.get_records("call")] == ["b"]
    assert caplog.get_records("call") == caplog.records
    caplog.clear()
    log.warning("c")
    assert [r.getMessage() for r in caplog.get_records("call")] == ["c"]


def test_setup_phase_survives_clear(caplog):
    assert caplog.get_records("setup") == []
