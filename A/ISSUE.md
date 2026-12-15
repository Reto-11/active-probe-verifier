# Incorrect monomials returned by `itermonomials` when `min_degrees` is provided

(sympy/sympy issue 21845. Summary of the opening post.)

**Problem.** Passing the optional `min_degrees` argument to
`sympy.itermonomials` causes valid mixed-variable monomials to be omitted. For
example, with three symbolic variables (`x1, x2, x3`) and `max_degrees=3,
min_degrees=3`, `itermonomials` only yields the single-variable cubes
(`x1**3, x2**3, x3**3`) and drops cross-terms of total degree 3 such as
`x1*x2**2` and `x2*x3**2`. The same missing-monomials behavior also happens
when `max_degrees` is greater than `min_degrees`.

**Expected behavior.** Consistent with the `itermonomials` documentation,
integer bounds must return all monomials whose total degree satisfies
`min_degrees <= total_degree(monom) <= max_degrees`, including mixed-variable
terms.
