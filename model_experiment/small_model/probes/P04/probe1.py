import itertools
from sympy import symbols, itermonomials, Poly, Mul, S, Symbol
from sympy.core.compatibility import iterable

x1, x2, x3 = symbols('x1 x2 x3')

def brute(vs, lo, hi):
    out = set()
    n = len(vs)
    for d in range(lo, hi + 1):
        for e in itertools.product(range(d + 1), repeat=n):
            if sum(e) == d:
                out.add(Mul(*[v**k for v, k in zip(vs, e)]))
    return out

# issue example
got = set(itermonomials([x1, x2, x3], 3, 3))
exp = brute([x1, x2, x3], 3, 3)
print("issue example equal:", got == exp, len(got), len(exp))
print("contains x1*x2**2:", x1*x2**2 in got)

ok = True
for vs in ([x1], [x1, x2], [x1, x2, x3]):
    for lo in range(0, 4):
        for hi in range(lo, 5):
            g = list(itermonomials(vs, hi, lo))
            if len(g) != len(set(g)):
                print("DUP", vs, lo, hi); ok = False
            if set(g) != brute(vs, lo, hi):
                print("MISMATCH", vs, lo, hi); ok = False
# default min_degrees (None) must equal 0..max
for hi in range(0, 4):
    if set(itermonomials([x1, x2], hi)) != brute([x1, x2], 0, hi):
        print("DEFAULT MISMATCH", hi); ok = False
# empty variables and max 0
print("empty:", list(itermonomials([], 0)), list(itermonomials([], 2)))
print("all ok:", ok)
