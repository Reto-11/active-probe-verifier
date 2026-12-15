from sympy import symbols, Symbol, Mul, S
from sympy.polys.monomials import itermonomials
from itertools import combinations_with_replacement

x1, x2, x3 = symbols('x1 x2 x3')
V = [x1, x2, x3]

def brute(vars_, lo, hi):
    out = set()
    for d in range(lo, hi + 1):
        for c in combinations_with_replacement(vars_, d):
            out.add(Mul(*c))
    return out

cases = [(V, 3, 3), (V, 3, 1), (V, 2, 4), (V, 0, 3), ([x1], 0, 0), ([x1, x2], 1, 2)]
for vs, hi, lo in cases:
    got = set(itermonomials(vs, hi, lo))
    exp = brute(vs, lo, hi)
    print(vs, lo, hi, got == exp, len(got), len(exp))
print(sorted(itermonomials(V, 3, 3), key=str))
print(list(itermonomials([], 0)))
print(list(itermonomials([], 2)))
print(len(list(itermonomials([x1, x2], 3, 2))))
A = Symbol('A', commutative=False)
B = Symbol('B', commutative=False)
nc = list(itermonomials([A, B, x1], 2, 1))
print(len(nc), len(set(nc)), sorted(map(str, nc)))
