import json
from shisai_replay import evidence as E

T = "x" * 13200
N = f"tests/test_a.py::test_big[{T}]"
N2 = f"tests/test_a.py::test_big[{T[:-1]}y]"

def lines(*recs):
    return "\n".join(json.dumps(r) for r in recs) + "\n"

def item(node, when, outcome, exc=""):
    return {"kind": "item", "nodeid": node, "when": when, "outcome": outcome,
            "exc_type": exc, "raised_in": "tests/test_a.py" if exc else ""}

sess = {"kind": "session", "exitstatus": 1}
data = lines(item(N, "setup", "passed"), item(N, "call", "failed", "AssertionError"),
             item(N, "teardown", "passed"),
             item(N2, "setup", "passed"), item(N2, "call", "passed"), item(N2, "teardown", "passed"),
             sess)
ev = E.from_pytest_reports(data, exit_code=1)
print("source", ev.source, "why", ev.why)
print("passed", ev.passed, "failed", ev.failed, "executed", ev.executed)
print("nodeids distinct", len({i.nodeid for i in ev.items}), "len", [len(i.nodeid) for i in ev.items])
print("failed item named", any(i.outcome == "failed" and i.nodeid == N for i in ev.items))
order = E.reported_order(data) if hasattr(E, "reported_order") else None
print("reported_order len", None if order is None else len(order))
