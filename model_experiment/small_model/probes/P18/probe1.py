import json
from shisai_replay import evidence as E

long_id = "tests/t.py::test_x[" + ("A" * 13200) + "]"
short_id = "tests/t.py::test_y"
lines = [
    {"kind": "item", "token": "t", "nodeid": long_id, "when": "call", "outcome": "failed", "exc_type": "AssertionError"},
    {"kind": "item", "token": "t", "nodeid": short_id, "when": "call", "outcome": "passed"},
    {"kind": "session", "token": "t", "exitstatus": 1},
]
data = "\n".join(json.dumps(x) for x in lines) + "\n"
ev = E.from_pytest_reports(data, exit_code=1, token="t")
print("type:", type(ev).__name__)
print("absent:", getattr(ev, "absent", None), getattr(ev, "why", None))
items = getattr(ev, "items", ())
print("n_items:", len(items))
for i in items:
    print(len(i.nodeid), i.outcome, i.nodeid[-12:])
