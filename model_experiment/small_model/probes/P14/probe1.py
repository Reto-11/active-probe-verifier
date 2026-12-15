from shisai_replay import evidence as e
from shisai_replay import safe

# two different long tests: same first 200 chars, texts differ in the middle,
# and the same segment after the last "[" in the parametrized id
a = "f.py::test_t[" + "A" * 4300 + "B1 [z]]"
b = "f.py::test_t[" + "A" * 4300 + "B2 [z]]"
# control: a different tail after the last "["
c = "f.py::test_t[" + "A" * 4300 + "B1]"
d = "f.py::test_t[" + "A" * 4300 + "B2]"

na = e._node_of(safe.view(a))
nb = e._node_of(safe.view(b))
nc = e._node_of(safe.view(c))
nd = e._node_of(safe.view(d))
print("len", len(a), "NODE_MAX", e.NODE_MAX)
print("a==b (distinct tests, same key):", na == nb, na[-40:])
print("c==d (control, expect False):", nc == nd)
print("short id kept:", e._node_of(safe.view("f.py::test_x[1]")))
