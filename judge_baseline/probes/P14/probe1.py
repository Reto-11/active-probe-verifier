import json
from shisai_replay import evidence as E

def line(node, when, outcome):
    return json.dumps({"kind": "item", "nodeid": node, "when": when, "outcome": outcome})

def run(nodes_outcomes, exit_code):
    ls = []
    for node, oc in nodes_outcomes:
        ls.append(line(node, "setup", "passed"))
        ls.append(line(node, "call", oc))
        ls.append(line(node, "teardown", "passed"))
    ls.append(json.dumps({"kind": "session", "exitstatus": exit_code, "collected": len(nodes_outcomes)}))
    ev = E.from_pytest_reports("\n".join(ls) + "\n", exit_code=exit_code)
    print(" source", ev.source, "executed", ev.executed, "passed", ev.passed,
          "exact", ev.exact, "why", getattr(ev, "why", None))
    for i in ev.items:
        print("   ", i.nodeid[:60], "...", i.nodeid[-40:], i.phase, i.outcome)
    return ev

base = "tests/test_pack.py::test_large_text_is_packed["
print("A: one long, passing")
run([(base + "x" * 13200 + "]", "passed"), ("tests/t.py::test_s", "passed")], 0)
print("B: two long differing at the end, one failing")
run([(base + "x" * 13200 + "a]", "passed"), (base + "x" * 13200 + "b]", "failed")], 1)
print("C: two long differing in the middle, text holds a bracket; one failing")
run([(base + "x" * 6000 + "P" + "x" * 6000 + " see [1] end]", "passed"),
     (base + "x" * 6000 + "Q" + "x" * 6000 + " see [1] end]", "failed")], 1)
print("D: two functions, same long text, long path")
p = "tests/" + "d/" * 100 + "test_pack.py::"
run([(p + "test_a[" + "x" * 13200 + "]", "passed"), (p + "test_b[" + "x" * 13200 + "]", "failed")], 1)
print("E: same long text, two short-named functions")
run([("tests/t.py::test_a[" + "x" * 13200 + "]", "passed"), ("tests/t.py::test_b[" + "x" * 13200 + "]", "failed")], 1)
