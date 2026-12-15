import json
import os
import tempfile

from shisai_replay import evidence as E

long1 = "tests/t.py::test_x[" + "a" * 13200 + "]"
long2 = long1[:-2] + "b]"
for n in (long1, long2):
    h = E.held_name(n)
    print("held len", len(h), "head", h[:30], "tail", h[-40:])
print("distinct long names differ:", E.held_name(long1) != E.held_name(long2))
print("deterministic:", E.held_name(long1) == E.held_name(long1))
print("4096 kept:", E.held_name("x" * 4096) == "x" * 4096)
print("4097 len:", len(E.held_name("x" * 4097)))
print("emoji/surrogate name len:", len(E.held_name("\ud800" * 5000)))

lines = [
    {"kind": "item", "nodeid": long1, "when": "call", "outcome": "passed"},
    {"kind": "item", "nodeid": long2, "when": "call", "outcome": "failed"},
    {"kind": "item", "nodeid": "tests/t.py::ok", "when": "call", "outcome": "passed"},
]
fd, path = tempfile.mkstemp(suffix=".jsonl")
with os.fdopen(fd, "w") as f:
    for r in lines:
        f.write(json.dumps(r) + "\n")
try:
    ev = E.from_pytest_reports(path, exit_code=1)
    text = repr(ev)
    print("evidence type", type(ev).__name__)
    print("evidence repr head:", text[:600])
    print("evidence repr len:", len(text))
    print("contains sha256 marker:", "sha256" in text)
except Exception as e:
    print("EXC", type(e).__name__, str(e)[:300])
