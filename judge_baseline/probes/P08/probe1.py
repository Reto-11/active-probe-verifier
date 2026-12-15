import json
from shisai_replay import evidence as E

base = "tests/test_x.py::test_large[" + "A café " * 2000
a = base + "X]"
b = base + "Y]"
c = "tests/test_x.py::test_large[" + "B" * 4068  # exactly 4096
d = c + "Z"  # 4097
print(len(c), len(d))


def run(outcomes, exit_code):
    lines = []
    for node, out in outcomes:
        for when in ("setup", "call", "teardown"):
            o = out if when == "call" else "passed"
            rec = {"kind": "item", "nodeid": node, "when": when, "outcome": o}
            if o == "failed":
                rec["exc_type"] = "AssertionError"
            lines.append(json.dumps(rec))
    lines.append(json.dumps({"kind": "session", "exitstatus": exit_code}))
    return E.from_pytest_reports("\n".join(lines) + "\n", exit_code=exit_code)


for label, oc, ec in [
    ("pass", [(a, "passed"), (b, "passed"), (c, "passed"), (d, "passed"), ("t.py::s", "passed")], 0),
    ("fail", [(a, "passed"), (b, "failed"), (c, "passed"), (d, "failed"), ("t.py::s", "passed")], 1),
]:
    ev = run(oc, ec)
    print("==", label)
    for f in ("source", "why", "passed", "failed", "errored", "skipped", "total", "exact", "verdict"):
        if hasattr(ev, f):
            print(" ", f, repr(getattr(ev, f))[:200])
    for f in ("failed_ids", "failing", "failures", "items", "failed_nodes"):
        if hasattr(ev, f):
            val = getattr(ev, f)
            try:
                print(" ", f, len(val), [(str(x)[:40], str(x)[-90:], len(str(x))) for x in val][:6])
            except Exception as e:
                print(" ", f, repr(val)[:300])
    print("  fields:", [k for k in vars(ev)] if hasattr(ev, "__dict__") else dir(ev))

print(E.held_name(a) != E.held_name(b), len(E.held_name(a)), E.held_name(c) == c, len(E.held_name(d)))
