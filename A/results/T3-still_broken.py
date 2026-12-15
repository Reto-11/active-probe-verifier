"""Run against the patched tree: shows itermonomials still violates the issue
when the integer bounds are SymPy Integers rather than builtin ints."""
from itertools import product
from sympy import symbols, S, Mul, degree, itermonomials

x, y, z = symbols("x y z")
vs = [x, y, z]

def want(vs, hi, lo):
    return {Mul(*[v**e for v, e in zip(vs, ex)])
            for ex in product(range(hi + 1), repeat=len(vs))
            if lo <= sum(ex) <= hi}

bad = 0
# Use 1: bounds written as SymPy integers.
r1 = set(itermonomials(vs, S(3), S(3)))
print("use 1 missing:", sorted(want(vs, 3, 3) - r1, key=str))
bad += r1 != want(vs, 3, 3)
# Use 2: bound taken from sympy.degree(), which returns a SymPy Integer.
f = x**2*y + z
d = degree(f, x) + degree(f, y)          # Integer 3
r2 = set(itermonomials(vs, 4, d))
print("use 2 missing:", sorted(want(vs, 4, 3) - r2, key=str))
bad += r2 != want(vs, 4, 3)
# Control: builtin ints are correct.
assert set(itermonomials(vs, 3, 3)) == want(vs, 3, 3)
print("VIOLATIONS:", bad)
raise SystemExit(0 if bad == 2 else 1)
