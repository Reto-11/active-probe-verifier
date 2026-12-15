import json, dataclasses
from shisai_replay import evidence as E

base = "tests/test_x.py::test_big[" + "A café " * 2000
a, b = base + "1]", base + "2]"
def line(node, when, outcome, **k):
    d = {"kind": "item", "nodeid": node, "when": when, "outcome": outcome}
    d.update(k)
    return json.dumps(d)
def run(outs, code):
    ls = []
    for node, o in outs:
        ls.append(line(node, "setup", "passed"))
        ls.append(line(node, "call", o, **({"exc_type": "AssertionError"} if o == "failed" else {})))
        ls.append(line(node, "teardown", "passed"))
    ls.append(json.dumps({"kind": "session", "exitstatus": code}))
    return E.from_pytest_reports("\n".join(ls) + "\n", exit_code=code)

for outs, code in (([(a, "passed"), (b, "passed"), ("t.py::s", "passed")], 0),
                   ([(a, "passed"), (b, "failed"), ("t.py::s", "passed")], 1)):
    ev = run(outs, code)
    d = dataclasses.asdict(ev) if dataclasses.is_dataclass(ev) else vars(ev)
    for k, v in d.items():
        s = repr(v)
        print(k, "=", s if len(s) < 200 else f"<len {len(s)}> ...{s[-60:]}")
    for k, v in d.items():
        if isinstance(v, (list, tuple)) and v and all(isinstance(x, str) for x in v):
            print("  names", k, [(len(x), x[-3:]) for x in v], "b in:", b in v, "a in:", a in v)
    print("-----")
