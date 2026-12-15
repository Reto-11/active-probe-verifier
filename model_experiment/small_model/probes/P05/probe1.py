from sympy import symbols
from sympy.polys.monomials import itermonomials

x1, x2, x3 = symbols('x1 x2 x3')

# Issue example: all degree-3 monomials in 3 variables
m = set(itermonomials([x1, x2, x3], 3, 3))
print("count:", len(m))
for name, mon in [("x1*x2**2", x1*x2**2), ("x2*x3**2", x2*x3**2),
                  ("x1*x2*x3", x1*x2*x3), ("x1**3", x1**3)]:
    print(name, mon in m)

# Mixed range: max 3, min 2 -> degree-2 cross terms should appear
m2 = set(itermonomials([x1, x2, x3], 3, 2))
print("x1*x2 in (3,2):", x1*x2 in m2, " x1*x2*x3 in (3,2):", x1*x2*x3 in m2)
