import json
from shisai_replay import evidence as E


def run(tag, name_a, name_b):
    L = []
    def item(node, when, outcome, **kw):
        L.append(json.dumps({"kind": "item", "nodeid": node, "when": when, "outcome": outcome, **kw}))
    # xfailed test
    item(name_a, "setup", "passed"); item(name_a, "call", "skipped", xfail=True); item(name_a, "teardown", "passed")
    # xpassed test
    item(name_b, "setup", "passed"); item(name_b, "call", "passed", xfail=True); item(name_b, "teardown", "passed")
    # failing test with who-raised
    f = name_a + "F"
    item(f, "setup", "passed")
    item(f, "call", "failed", exc_type="AssertionError", raised_in="pkg/mod.py", own_frame=True,
         raised_by="test", digest="ab" * 16, said="assert 1 == 2", probe=True)
    item(f, "teardown", "passed")
    # subtest failure on passing parent
    s = name_a + "S"
    item(s, "setup", "passed")
    item(s, "call", "failed", sub=True, exc_type="AssertionError", raised_in="pkg/mod.py")
    item(s, "call", "passed")
    item(s, "teardown", "passed")
    L.append(json.dumps({"kind": "session", "exitstatus": 1}))
    ev = E.from_pytest_reports("\n".join(L) + "\n", exit_code=1)
    print(tag, "source:", getattr(ev, "source", None), "why:", getattr(ev, "why", None), "exact:", getattr(ev, "exact", None))
    for k in ("passed", "failed", "skipped", "xfailed", "xpassed", "errored", "total"):
        if hasattr(ev, k):
            print("  ", k, getattr(ev, k))
    for it in ev.items:
        d = {k: (v if not isinstance(v, str) or len(v) < 60 else v[:20] + "...len%d" % len(v))
             for k, v in vars(it).items()} if hasattr(it, "__dict__") else it
        if not hasattr(it, "__dict__"):
            import dataclasses
            d = {k: (v if not isinstance(v, str) or len(v) < 60 else v[:20] + "...len%d" % len(v))
                 for k, v in dataclasses.asdict(it).items()}
        print("  ", d)


run("SHORT", "t.py::test_a[x]", "t.py::test_b[x]")
long = "y" * 5000
run("LONG", "t.py::test_a[%s]" % long, "t.py::test_b[%s]" % long)
# two long ids differing only at the tail
L = []
for suffix, out in (("1", "passed"), ("2", "failed")):
    n = "t.py::test_c[%s%s]" % (long, suffix)
    for w in ("setup", "call", "teardown"):
        L.append(json.dumps({"kind": "item", "nodeid": n, "when": w,
                             "outcome": out if w == "call" else "passed"}))
L.append(json.dumps({"kind": "session", "exitstatus": 1}))
ev = E.from_pytest_reports("\n".join(L) + "\n", exit_code=1)
print("DISTINCT", len(ev.items), [(len(i.node) if hasattr(i, "node") else i, getattr(i, "outcome", None)) for i in ev.items])
