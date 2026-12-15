import json
from shisai_replay import evidence as E
L = "A detailed clinical report with caf\xe9 notes. " * 320
A = f"t/test_x.py::test_p[{L}]"; B = f"t/test_x.py::test_p[{L[:-1]}?]"
def line(n, w, o="passed"): return json.dumps({"kind": "item", "nodeid": n, "when": w, "outcome": o})
def three(n, o="passed"): return [line(n, "setup"), line(n, "call", o), line(n, "teardown")]
def run(lines, ec, st):
    return E.from_pytest_reports("\n".join(lines + [json.dumps({"kind": "session", "exitstatus": st})]) + "\n", exit_code=ec)
print(len(A))
ev = run(three("t::s") + three(A) + three(B), 0, 0)
print(ev.structured, repr(ev.why), ev.passed, ev.failed, ev.executed, len({i.nodeid for i in ev.items}))
ev = run(three("t::s") + three(A) + three(B, "failed"), 1, 1)
print(ev.structured, repr(ev.why), ev.passed, ev.failed, ev.executed)
f = [i for i in ev.items if i.outcome == "failed"]
print(len(f), f[0].nodeid == B)
for a in dir(ev):
    if "fail" in a.lower():
        v = getattr(ev, a)
        if not callable(v): print(a, str(v)[:80], len(str(v)))
# collect skip w/ long id, and wrong type
ev = run([json.dumps({"kind": "collect", "nodeid": A, "outcome": "skipped"})] + three("t::s"), 0, 0)
print(ev.structured, repr(ev.why), ev.passed, getattr(ev, "skipped", None))
ev = run([json.dumps({"kind": "item", "nodeid": 5, "when": "call", "outcome": "passed"})], 0, 0)
print(ev.structured, repr(ev.why))
