from itertools import product
from sympy import symbols, itermonomials, Mul, S
from sympy.polys.monomials import monomial_count
x = symbols('x1:4'); a, b = symbols('a b', commutative=False)
ok = True
for n in range(0, 4):
    vs = x[:n]
    for mx in range(0, 5):
        for mn in range(0, 6):
            got = set(itermonomials(vs, mx, mn))
            exp = set()
            for e in product(range(mx + 1), repeat=n):
                if mn <= sum(e) <= mx:
                    exp.add(Mul(*[v**k for v, k in zip(vs, e)]))
            if got != exp:
                ok = False; print('MISMATCH', n, mx, mn, got ^ exp)
print('comm ok', ok)
print(sorted(map(str, itermonomials(x, 3, 3))))
for mx in range(0, 4):
    for mn in range(0, 4):
        got = set(itermonomials([a, b], mx, mn))
        exp = set()
        for d in range(mn, mx + 1):
            for t in product([a, b], repeat=d):
                exp.add(Mul(*t))
        if got != exp:
            print('NC MISMATCH', mx, mn, got ^ exp)
print('nc done')
print(set(itermonomials([x[0], a, b], 2, 2)))
print(set(itermonomials(x[:2], [2, 2], [1, 1])), set(itermonomials(x[:2], 2)))
