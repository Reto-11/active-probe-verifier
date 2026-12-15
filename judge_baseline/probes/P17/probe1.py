import json
from shisai_replay import evidence as E

base = "tests/t.py::test_x[" + "A" * 13200
a, b, c = base + "1]", base + "2]", base + "café]"
lines = []
for node, out in ((a, "passed"), (b, "failed"), (c, "passed"), ("tests/t.py::test_s", "passed")):
    for when in ("setup", "call", "teardown"):
        o = out if when == "call" else "passed"
        d = {"kind": "item", "nodeid": node, "when": when, "outcome": o}
        if o == "failed":
            d["exc_type"] = "AssertionError"
        lines.append(json.dumps(d))
lines.append(json.dumps({"kind": "session", "exitstatus": 1}))
ev = E.from_pytest_reports("\n".join(lines) + "\n", exit_code=1)
print("source", getattr(ev, "source", None), "why", getattr(ev, "why", None))
for f in ("passed", "failed", "skipped", "errored", "total"):
    print(f, getattr(ev, f, "n/a"))
print("n items", len(ev.items), "distinct", len({i.nodeid for i in ev.items}))
for i in ev.items:
    print(i.outcome, len(i.nodeid), i.nodeid[-6:], i.nodeid in (a, b, c, "tests/t.py::test_s"))
# all-pass variant
lines2 = [l.replace('"failed"', '"passed"') for l in lines[:-1]] + [json.dumps({"kind": "session", "exitstatus": 0})]
ev2 = E.from_pytest_reports("\n".join(lines2) + "\n", exit_code=0)
print("pass run: source", ev2.source, "passed", getattr(ev2, "passed", "n/a"), "items", len(ev2.items))
# huge id (200k)
big = "tests/t.py::test_x[" + "B" * 200000 + "]"
l3 = [json.dumps({"kind": "item", "nodeid": big, "when": w, "outcome": "passed"}) for w in ("setup", "call", "teardown")]
l3.append(json.dumps({"kind": "session", "exitstatus": 0}))
ev3 = E.from_pytest_reports("\n".join(l3) + "\n", exit_code=0)
print("big: source", ev3.source, "why", getattr(ev3, "why", None), "items", len(ev3.items))
