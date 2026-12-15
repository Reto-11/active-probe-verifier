from itertools import product
from sympy import symbols, Mul, S, Poly
from sympy.polys.monomials import itermonomials
from sympy.abc import x, y, z, w
a, b, c = symbols('a b c', commutative=False)

def brute(vs, mx, mn):
    out = set()
    for d in range(mn, mx + 1):
        for item in product(vs, repeat=d):
            out.add(Mul(*item))
    return out

bad = 0
for vs in ([x], [x, y], [x, y, z], [x, y, z, w], [a, b], [x, a, b], [x, y, a], [a, b, c], [x, y, a, b]):
    for mx in range(0, 5):
        for mn in range(0, mx + 2):
            got = list(itermonomials(vs, mx, mn))
            exp = brute(vs, mx, mn) if mn <= mx else set()
            if set(got) != exp or len(got) != len(set(got)):
                bad += 1
                print("MISMATCH", vs, mx, mn, len(got), len(exp))
print("bad", bad)
x1, x2, x3 = symbols('x1 x2 x3')
print(sorted(itermonomials([x1, x2, x3], 3, min_degrees=3), key=str))
print(len(set(itermonomials([x1, x2, x3], 4, 3))), len(set(itermonomials([x1,x2,x3], 2))))
print(list(itermonomials([], 2)), list(itermonomials([], 2, 1)), list(itermonomials([x], 0)), list(itermonomials((x, y), 1)))
print(sorted(itermonomials([x, y], [2, 1], [1, 0]), key=str))
print(list(itermonomials([x, x], 2)), list(itermonomials([x, x**2], 2, 1)))
for args in (([x, y], -1), ([x, y], 2, -1)):
    try:
        print(list(itermonomials(*args)))
    except Exception as e:
        print(type(e).__name__, e)
