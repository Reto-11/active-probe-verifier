from sympy import symbols, Integer, Poly
from sympy.polys.monomials import itermonomials
from sympy.core.add import Add

x1, x2, x3 = symbols('x1 x2 x3')
V = [x1, x2, x3]

def brute(vs, lo, hi):
    out = set()
    import itertools
    for e in itertools.product(range(hi + 1), repeat=len(vs)):
        if lo <= sum(e) <= hi:
            m = 1
            for v, k in zip(vs, e):
                m *= v**k
            out.add(m)
    return out

for lo, hi in [(3, 3), (1, 3), (2, 4), (0, 2)]:
    expect = brute(V, lo, hi)
    got_int = set(itermonomials(V, hi, lo))
    got_sym = set(itermonomials(V, Integer(hi), Integer(lo)))
    print("int   ", lo, hi, "ok" if got_int == expect else
          ("MISSING %d EXTRA %d" % (len(expect - got_int), len(got_int - expect))))
    print("sympy ", lo, hi, "ok" if got_sym == expect else
          ("MISSING %d EXTRA %d" % (len(expect - got_sym), len(got_sym - expect))))
    if got_sym != expect:
        print("   sample missing:", sorted(map(str, expect - got_sym))[:4])

# noncommutative check
from sympy import Symbol
a, b = symbols('a b', commutative=False)
na = set(itermonomials([a, b], 3, 3))
print("noncomm int 3,3 count:", len(na), sorted(map(str, na))[:6])
