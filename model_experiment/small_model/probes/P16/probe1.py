import logging
import _pytest.logging as pl

h = pl.LogCaptureHandler()
lg = logging.getLogger("probe_p16")
lg.addHandler(h)
lg.setLevel(logging.DEBUG)

class Fake:
    pass

# Mimic the phase wiring: stash list shared with handler.records
store = {"call": []}
h.records = store["call"]
lg.warning("before")
assert len(store["call"]) == 1

# caplog.clear() in the patched code path
h.clear()
assert store["call"] is h.records, "link broken"
assert store["call"] == [], "not empty after clear"
lg.warning("after1")
lg.warning("after2")
assert len(store["call"]) == 2, store["call"]
assert len(h.records) == 2
print("PROBE OK: link preserved, post-clear records visible via stored list")
