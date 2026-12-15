import logging
import sys

import pytest


def test_divergence(caplog):
    caplog.clear()
    logging.getLogger("probe").warning("a")
    caplog.set_level(logging.ERROR)
    got = caplog.get_records("call")
    print("\nget_records(call) =", [r.getMessage() for r in got])
    print("caplog.records    =", [r.getMessage() for r in caplog.records])
    assert got == caplog.records


if __name__ == "__main__":
    sys.exit(pytest.main(["-s", "-q", "-p", "no:cacheprovider", __file__]))
