import json
from shisai_replay import evidence as E

head = "tests/test_x.py::test_big[" + "a" * 6000
tail = "b" * 6000 + "]"
n1 = head + "MIDDLE-ONE" + tail
n2 = head + "MIDDLE-TWO" + tail


def run(o1, o2, code):
    lines = []
    for node, out in ((n1, o1), (n2, o2), ("tests/test_x.py::test_small", "passed")):
        for when in ("setup", "call", "teardown"):
            lines.append(json.dumps({"kind": "item", "nodeid": node, "when": when,
                                     "outcome": out if when == "call" else "passed"}))
    lines.append(json.dumps({"kind": "session", "exitstatus": code}))
    ev = E.from_pytest_reports("\n".join(lines) + "\n", exit_code=code)
    print("---", o1, o2)
    for k in ("source", "passed", "failed", "skipped", "errored", "exact", "why"):
        print(k, getattr(ev, k, "<none>"))
    items = getattr(ev, "items", None) or ()
    print("n items", len(items))
    for it in items:
        print("  ", len(it.node if hasattr(it, "node") else str(it)), getattr(it, "outcome", it))
    ff = getattr(ev, "failed_nodes", None)
    if ff is not None:
        print("failed_nodes lens", [len(x) for x in ff])


run("passed", "passed", 0)
run("passed", "failed", 1)
run("failed", "passed", 1)
