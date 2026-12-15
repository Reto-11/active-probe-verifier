import json
from shisai_replay import evidence as E

for n in (5850, 8000, 8200, 13200):
    text = "a detailed clinical report with café notes. " * (n // 50 + 1)
    text = text[:n]
    node = f"tests/test_text.py::test_large_text_is_packed[{text}]"
    lines = [
        json.dumps({"kind": "item", "nodeid": node, "when": w, "outcome": "passed"})
        for w in ("setup", "call", "teardown")
    ]
    lines.append(json.dumps({"kind": "session", "exitstatus": 0}))
    ev = E.from_pytest_reports("\n".join(lines) + "\n", exit_code=0)
    print(len(node), "structured=", ev.structured, "why=", repr(ev.why),
          "passed=", ev.passed, "executed=", ev.executed)
