import json
from shisai_replay import evidence as E

base = "tests/test_x.py::test_big[" + "A café " * 2000
ids = [base + "one]", base + "two]", base + "x" * 5000 + "]", "tests/test_x.py::test_short",
       "t.py::t[" + "y" * 4087 + "]", "t.py::t[" + "y" * 4088 + "]", "t.py::t[" + "y" * 4089 + "]",
       "t.py::t[\ud800" + "z" * 6000 + "]"]
print([len(i) for i in ids])
lines = []
for i, nid in enumerate(ids):
    for when in ("setup", "call", "teardown"):
        out = "failed" if (i == 1 and when == "call") else "passed"
        d = {"kind": "item", "nodeid": nid, "when": when, "outcome": out}
        if out == "failed":
            d["exc_type"] = "AssertionError"
        lines.append(json.dumps(d))
for code, fail in ((1, True), (0, False)):
    ls = [l if fail else l.replace('"failed"', '"passed"') for l in lines]
    ls.append(json.dumps({"kind": "session", "exitstatus": code}))
    ev = E.from_pytest_reports("\n".join(ls) + "\n", exit_code=code)
    print("---", code)
    for f in ("source", "passed", "failed", "errored", "skipped", "exact", "why"):
        print(f, getattr(ev, f, "<none>"))
    for f in ("failed_names", "failing", "failures", "items"):
        got = getattr(ev, f, None)
        if got is not None:
            got = list(got)
            print(f, len(got), [(str(g)[:40], str(g)[-110:], len(str(g))) for g in got][:9])
    print([a for a in dir(ev) if not a.startswith("_")])
hs = [E.held_name(i) for i in ids]
print(len(set(hs)), [len(h) for h in hs], hs[1] == E.held_name(ids[1]))
print(hs[0][-100:])
