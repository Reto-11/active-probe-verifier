import json
from shisai_replay import evidence as E

def line(node, when="call", outcome="passed"):
    return json.dumps({"kind": "item", "nodeid": node, "when": when, "outcome": outcome})

def run(*lines, exit_code=0, status=0):
    end = json.dumps({"kind": "session", "exitstatus": status})
    return E.from_pytest_reports("\n".join([*lines, end]) + "\n", exit_code=exit_code)

def three(node, outcome="passed"):
    return [line(node, "setup"), line(node, "call", outcome), line(node, "teardown")]

for n in (13200, 40000):
    T = "x" * n
    node = f"tests/test_big.py::test_packed[{T}]"
    ev = run(*three(node), exit_code=0, status=0)
    print(n, "pass:", ev.structured, repr(ev.why)[:200], ev.passed, ev.failed, ev.executed)
    ev = run(*three(node, "failed"), exit_code=1, status=1)
    print(n, "fail:", ev.structured, repr(ev.why)[:200], ev.passed, ev.failed,
          [i.nodeid[-30:] for i in ev.items if i.outcome == "failed"])
