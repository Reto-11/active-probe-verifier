import json
from shisai_replay import evidence as E

LONG = "a detailed clinical report with notes. " * 150
N = f"tests/test_text.py::test_kept[{LONG}]"
S = "tests/test_text.py::test_short"


def L(node, when, outcome):
    return json.dumps({"kind": "item", "nodeid": node, "when": when, "outcome": outcome})


end = json.dumps({"kind": "session", "exitstatus": 1})

# case 1: long test errors in setup (no call line); short test passes
c1 = "\n".join([L(S, "setup", "passed"), L(S, "call", "passed"), L(S, "teardown", "passed"),
                L(N, "setup", "failed"), end]) + "\n"
# case 2: long test passes call, teardown fails
c2 = "\n".join([L(S, "setup", "passed"), L(S, "call", "passed"), L(S, "teardown", "passed"),
                L(N, "setup", "passed"), L(N, "call", "passed"), L(N, "teardown", "failed"),
                end]) + "\n"
# case 3: same as case 2 but short-named (control)
N2 = "tests/test_text.py::test_short_teardown_fail"
c3 = "\n".join([L(S, "setup", "passed"), L(S, "call", "passed"), L(S, "teardown", "passed"),
                L(N2, "setup", "passed"), L(N2, "call", "passed"), L(N2, "teardown", "failed"),
                end]) + "\n"
for name, c in [("setup_error_long", c1), ("teardown_fail_long", c2), ("teardown_fail_short", c3)]:
    ev = E.from_pytest_reports(c, exit_code=1)
    print(name, ev.source, ev.structured, ev.passed, ev.failed, ev.errored, ev.executed,
          [(i.nodeid[-20:], i.outcome, i.phase) for i in ev.items], ev.why)
