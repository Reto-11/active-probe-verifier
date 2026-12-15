"""Task test: one test with a very long name must not cost the whole run's evidence."""
import json

from shisai_replay import evidence as E

LONG_A = "a detailed clinical report with notes. " * 150          # 5,850 characters
LONG_B = LONG_A[:-2] + "!!"                                       # as long, differs at its end
NODE_A, NODE_B = f"tests/test_text.py::test_kept[{LONG_A}]", f"tests/test_text.py::test_kept[{LONG_B}]"


def _line(node, when="call", outcome="passed"):
    return json.dumps({"kind": "item", "nodeid": node, "when": when, "outcome": outcome})


def _run(*lines, exit_code=0, status=0):
    end = json.dumps({"kind": "session", "exitstatus": status})
    return E.from_pytest_reports("\n".join([*lines, end]) + "\n", exit_code=exit_code)


def _three(node, outcome="passed"):
    return [_line(node, "setup"), _line(node, "call", outcome), _line(node, "teardown")]


def test_a_run_with_one_long_named_test_keeps_its_evidence():
    ev = _run(*_three("tests/test_text.py::test_short"), *_three(NODE_A))
    assert ev.structured and ev.why == "", ev.why
    assert (ev.passed, ev.failed, ev.executed) == (2, 0, 2)


def test_two_long_names_that_differ_only_at_their_end_stay_two_tests():
    ev = _run(*_three(NODE_A), *_three(NODE_B, "failed"), exit_code=1, status=1)
    assert ev.structured and (ev.passed, ev.failed) == (1, 1)
    assert sorted(i.outcome for i in ev.items) == ["failed", "passed"]
    assert len({i.nodeid for i in ev.items}) == 2
