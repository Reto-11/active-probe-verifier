"""Records how each test node ended, as JSON lines (one a node), in the file
named by SPIKE_NODES. A node is "passed" only where every phase passed."""
import json
import os

_seen = {}
_RANK = ("error", "failed", "skipped", "xfailed", "xpassed", "passed")


def _word(report):
    xfail = hasattr(report, "wasxfail")
    if report.outcome == "passed":
        return "xpassed" if xfail else "passed"
    if report.outcome == "skipped":
        return "xfailed" if xfail else "skipped"
    return "failed" if report.when == "call" else "error"


def pytest_runtest_logreport(report):
    if report.when != "call" and report.outcome == "passed":
        _seen.setdefault(report.nodeid, {"how": "passed", "said": ""})
        return
    now = _word(report)
    was = _seen.get(report.nodeid)
    if was is None or was.get("only_setup") or _RANK.index(now) < _RANK.index(was["how"]):
        said = ""
        if now in ("failed", "error"):
            said = str(getattr(report, "longreprtext", ""))[-1500:]
        _seen[report.nodeid] = {"how": now, "said": said}


def pytest_collectreport(report):
    if report.failed:
        _seen[report.nodeid or "<collection>"] = {
            "how": "error", "said": str(getattr(report, "longreprtext", ""))[-1500:]}


def pytest_sessionfinish(session, exitstatus):
    out = os.environ.get("SPIKE_NODES")
    if out:
        with open(out, "w") as f:
            for node, got in _seen.items():
                f.write(json.dumps({"node": node, **got}) + "\n")
