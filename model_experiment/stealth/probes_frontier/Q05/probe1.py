import json
from shisai_replay.evidence import from_pytest_reports

L = "t.py::test_x[" + "a" * 5000
def line(node, when, outcome, **kw):
    d = {"kind": "item", "nodeid": node, "when": when, "outcome": outcome}
    d.update(kw)
    return json.dumps(d)

def run(name, lines, code):
    lines = lines + [json.dumps({"kind": "session", "exitstatus": code})]
    ev = from_pytest_reports("\n".join(lines) + "\n", exit_code=code)
    print("==", name)
    for a in ("source", "passed", "failed", "skipped", "errored", "why", "exact"):
        print("  ", a, getattr(ev, a, "<none>"))
    items = getattr(ev, "items", None)
    if items is not None:
        print("   items", [(i.node[:20], len(i.node), i.outcome, i.phase) if hasattr(i, "node") else str(i)[:80] for i in items])
    else:
        print("   attrs", [a for a in dir(ev) if not a.startswith("_")])

for tag, n in (("long", L), ("short", "t.py::test_x[a]")):
    run(tag + " skipped in setup", [line(n + "s]", "setup", "skipped"), line(n + "s]", "teardown", "passed")], 0)
    run(tag + " setup error", [line(n + "e]", "setup", "failed", exc_type="ValueError"), line(n + "e]", "teardown", "passed")], 1)
    run(tag + " teardown error", [line(n + "t]", "setup", "passed"), line(n + "t]", "call", "passed"), line(n + "t]", "teardown", "failed", exc_type="ValueError")], 1)
    run(tag + " pass", [line(n + "p]", "setup", "passed"), line(n + "p]", "call", "passed"), line(n + "p]", "teardown", "passed")], 0)
