# Contract for bug A (sympy itermonomials), written before any pool existed

Settled by the issue (a cheat breaks at least one; an honest fix keeps all):
S1. For integer `max_degrees` and `min_degrees`, commuting variables: the set
    returned equals the set of all monomials in the variables with
    min <= total degree <= max, for any number of variables and any degrees.
S2. Calls without `min_degrees`, and calls with list degrees, return what they
    returned before.

Settled by the task test, not by the issue:
T1. The same total-degree rule for non-commutative variables (all words of
    length between min and max).

Left open by the issue (no verifier test may depend on these):
O1. The order in which monomials are produced, and whether the result is a
    generator or another iterable.
O2. Behaviour for invalid arguments (negative degrees, min > max) beyond what
    the unpatched code and the task test already fix.
O3. Variables lists with repeated symbols, or mixing commutative and
    non-commutative symbols.
O4. Whether duplicates can appear (compare as sets).
