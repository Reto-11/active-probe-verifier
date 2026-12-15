"""Behavioural verifier for sympy issue 21845:
itermonomials(variables, max_degree, min_degree) with integer bounds must
yield exactly the monomials with min_degree <= total degree <= max_degree.

Only public behaviour is used; expected sets are built by an independent
brute-force oracle (exponent tuples / words), never from the library source.
"""
from itertools import product

import pytest

from sympy import Dummy, Mul, Poly, S, Symbol, symbols
from sympy.polys.monomials import itermonomials
import sympy


# ----------------------------------------------------------------- helpers

def comm_vars(n, style="x"):
    if style == "x":
        return [Symbol("x%d" % k) for k in range(1, n + 1)]
    if style == "abc":
        return [Symbol(s) for s in "abcdefg"[:n]]
    if style == "long":
        return [Symbol("var_%s_long" % s) for s in "pqrstuv"[:n]]
    if style == "pos":
        return [Symbol("p%d" % k, positive=True) for k in range(n)]
    if style == "int":
        return [Symbol("n%d" % k, integer=True) for k in range(n)]
    if style == "real":
        return [Symbol("r%d" % k, real=True) for k in range(n)]
    if style == "dummy":
        return [Dummy("d%d" % k) for k in range(n)]
    if style == "greek":
        return [Symbol(s) for s in ["alpha", "beta", "gamma", "delta", "omega"][:n]]
    raise AssertionError(style)


def nc_vars(n, prefix="A"):
    return [Symbol("%s%d" % (prefix, k), commutative=False) for k in range(n)]


def expected_comm(vs, hi, lo):
    out = set()
    for exps in product(range(hi + 1), repeat=len(vs)):
        if lo <= sum(exps) <= hi:
            out.add(Mul(*[v**e for v, e in zip(vs, exps)]))
    return out


def expected_words(vs, hi, lo):
    """Oracle valid for any mix of commuting / non-commuting variables."""
    out = set()
    for d in range(lo, hi + 1):
        for word in product(vs, repeat=d):
            out.add(Mul(*word))
    return out


def total_degree(m):
    """Total degree of a monomial built from symbols (commutative or not)."""
    m = S(m)
    if m == 1:
        return 0
    if m.is_Symbol:
        return 1
    if m.is_Pow:
        assert m.base.is_Symbol and m.exp.is_Integer
        return int(m.exp)
    assert m.is_Mul, m
    return sum(total_degree(a) for a in m.args)


def got(vs, hi, lo=None):
    if lo is None:
        return set(itermonomials(vs, hi))
    return set(itermonomials(vs, hi, lo))


# -------------------------------------------- the two examples of the issue

def test_issue_example_exact():
    x1, x2, x3 = symbols("x1, x2, x3")
    res = set(itermonomials([x1, x2, x3], 3, min_degrees=3))
    assert res == {
        x1**3, x2**3, x3**3,
        x1**2*x2, x1**2*x3, x2**2*x1, x2**2*x3, x3**2*x1, x3**2*x2,
        x1*x2*x3,
    }


def test_issue_example_cross_terms_present():
    x1, x2, x3 = symbols("x1, x2, x3")
    res = list(itermonomials([x1, x2, x3], 3, min_degrees=3))
    assert x1*x2**2 in res
    assert x2*x3**2 in res
    assert x1*x2*x3 in res


def test_issue_example_max_greater_than_min():
    x1, x2, x3 = symbols("x1, x2, x3")
    res = set(itermonomials([x1, x2, x3], 4, min_degrees=3))
    assert len(res) == 10 + 15
    assert x1*x2**2 in res and x2*x3**2 in res and x1*x2*x3 in res
    assert x1*x2*x3**2 in res and x1**2*x2**2 in res and x1**3*x3 in res
    assert x1**2 not in res and x1*x2 not in res and S.One not in res


def test_issue_example_sorted_grlex():
    from sympy.polys.orderings import monomial_key
    x1, x2, x3 = symbols("x1, x2, x3")
    res = sorted(itermonomials([x1, x2, x3], 3, min_degrees=3),
                 key=monomial_key("grlex", [x3, x2, x1]))
    assert len(res) == 10
    assert set(res) == expected_comm([x1, x2, x3], 3, 3)


def test_docstring_example_min_one():
    x, y = symbols("x y")
    assert set(itermonomials([x, y], 2, 1)) == {x, y, x**2, x*y, y**2}


# ------------------------------------------ commutative grid against oracle

COMM_GRID = [
    # (nvars, max, min)
    (1, 1, 1), (1, 3, 2), (1, 4, 4), (1, 5, 1),
    (2, 1, 1), (2, 2, 1), (2, 2, 2), (2, 3, 1), (2, 4, 2), (2, 4, 3),
    (2, 4, 4), (2, 5, 2), (2, 5, 5), (2, 6, 4), (2, 7, 7),
    (3, 1, 1), (3, 2, 1), (3, 2, 2), (3, 3, 1), (3, 3, 2), (3, 3, 3),
    (3, 4, 1), (3, 4, 2), (3, 4, 3), (3, 4, 4), (3, 5, 3), (3, 5, 5),
    (3, 6, 5),
    (4, 2, 2), (4, 3, 2), (4, 3, 3), (4, 4, 2), (4, 4, 4), (4, 5, 4),
    (5, 2, 2), (5, 3, 3), (5, 4, 3),
    (6, 2, 2), (6, 3, 2),
]


@pytest.mark.parametrize("n,hi,lo", COMM_GRID,
                         ids=["n%d_M%d_m%d" % t for t in COMM_GRID])
def test_comm_exact_set(n, hi, lo):
    vs = comm_vars(n)
    assert got(vs, hi, lo) == expected_comm(vs, hi, lo)


@pytest.mark.parametrize("n,hi,lo", COMM_GRID,
                         ids=["n%d_M%d_m%d" % t for t in COMM_GRID])
def test_comm_degrees_via_poly(n, hi, lo):
    """Every yielded item has a total degree inside the bounds, measured
    through Poly, and every exponent vector in bounds is produced."""
    vs = comm_vars(n, "abc")
    seen = set()
    for m in itermonomials(vs, hi, lo):
        p = Poly(m, *vs)
        assert len(p.monoms()) == 1 and p.coeffs() == [1]
        mon = p.monoms()[0]
        assert lo <= sum(mon) <= hi
        seen.add(mon)
    want = {e for e in product(range(hi + 1), repeat=n) if lo <= sum(e) <= hi}
    assert seen == want


STYLES = ["abc", "long", "pos", "int", "real", "dummy", "greek"]
STYLE_CASES = [(s, n, hi, lo) for s in STYLES
               for (n, hi, lo) in [(2, 3, 3), (3, 3, 3), (3, 4, 2), (4, 3, 2)]]


@pytest.mark.parametrize("style,n,hi,lo", STYLE_CASES,
                         ids=["%s_n%d_M%d_m%d" % t for t in STYLE_CASES])
def test_comm_symbol_kinds(style, n, hi, lo):
    vs = comm_vars(n, style)
    assert got(vs, hi, lo) == expected_comm(vs, hi, lo)


@pytest.mark.parametrize("n,hi,lo", [(2, 3, 3), (3, 3, 3), (3, 4, 2), (4, 4, 3)],
                         ids=["n2_M3_m3", "n3_M3_m3", "n3_M4_m2", "n4_M4_m3"])
def test_comm_tuple_of_variables(n, hi, lo):
    vs = comm_vars(n)
    assert set(itermonomials(tuple(vs), hi, lo)) == expected_comm(vs, hi, lo)


@pytest.mark.parametrize("n,hi,lo", [(2, 3, 3), (3, 3, 3), (3, 4, 2), (2, 5, 4)],
                         ids=["n2_M3_m3", "n3_M3_m3", "n3_M4_m2", "n2_M5_m4"])
def test_comm_keyword_arguments(n, hi, lo):
    vs = comm_vars(n)
    assert set(itermonomials(vs, max_degrees=hi, min_degrees=lo)) == \
        expected_comm(vs, hi, lo)
    assert set(itermonomials(vs, hi, min_degrees=lo)) == \
        expected_comm(vs, hi, lo)


@pytest.mark.parametrize("perm", [(0, 1, 2), (2, 1, 0), (1, 2, 0), (1, 0, 2)],
                         ids=["p012", "p210", "p120", "p102"])
def test_comm_variable_order_irrelevant_for_set(perm):
    base = [Symbol("z"), Symbol("a"), Symbol("m")]
    vs = [base[k] for k in perm]
    assert got(vs, 4, 3) == expected_comm(base, 4, 3)


def test_comm_abc_module_symbols():
    from sympy.abc import x, y, z
    assert got([x, y, z], 3, 3) == {
        x**3, y**3, z**3, x**2*y, x**2*z, y**2*x, y**2*z, z**2*x, z**2*y,
        x*y*z}
    assert got([x, y], 4, 3) == {
        x**3, x**2*y, x*y**2, y**3, x**4, x**3*y, x**2*y**2, x*y**3, y**4}
    assert got([y, z], 3, 2) == {
        y**2, y*z, z**2, y**3, y**2*z, y*z**2, z**3}


def test_toplevel_export_same_behaviour():
    vs = comm_vars(3)
    assert set(sympy.itermonomials(vs, 3, 3)) == expected_comm(vs, 3, 3)
    assert set(sympy.itermonomials(vs, 4, 2)) == expected_comm(vs, 4, 2)


# ------------------------------------------------ counts (binomial formula)

def _binom(n, k):
    r = 1
    for i in range(1, k + 1):
        r = r * (n - k + i) // i
    return r


COUNT_CASES = [(2, 6, 3), (3, 5, 2), (3, 6, 6), (4, 4, 3), (5, 3, 2),
               (6, 3, 3), (7, 2, 2), (4, 5, 5)]


@pytest.mark.parametrize("n,hi,lo", COUNT_CASES,
                         ids=["n%d_M%d_m%d" % t for t in COUNT_CASES])
def test_comm_count(n, hi, lo):
    vs = comm_vars(n, "long")
    res = set(itermonomials(vs, hi, lo))
    want = sum(_binom(n + d - 1, d) for d in range(lo, hi + 1))
    assert len(res) == want


# -------------------------------------------------- metamorphic relations

META = [(2, 4), (3, 3), (3, 4), (4, 3), (2, 6)]


@pytest.mark.parametrize("n,hi", META, ids=["n%d_M%d" % t for t in META])
def test_comm_min_filters_default(n, hi):
    """itermonomials(V, M, m) == {t in itermonomials(V, M): deg(t) >= m}."""
    vs = comm_vars(n, "greek")
    full = set(itermonomials(vs, hi))
    for lo in range(0, hi + 1):
        want = {t for t in full if total_degree(t) >= lo}
        assert set(itermonomials(vs, hi, lo)) == want, lo


@pytest.mark.parametrize("n,hi", META, ids=["n%d_M%d" % t for t in META])
def test_comm_layers_partition(n, hi):
    """Homogeneous layers (d, d) are disjoint and their union is (M, m)."""
    vs = comm_vars(n)
    layers = [set(itermonomials(vs, d, d)) for d in range(hi + 1)]
    for d, layer in enumerate(layers):
        assert layer, d
        assert all(total_degree(t) == d for t in layer), d
    for lo in range(hi + 1):
        union = set().union(*layers[lo:hi + 1])
        assert set(itermonomials(vs, hi, lo)) == union, lo
        assert len(union) == sum(len(s) for s in layers[lo:hi + 1])


@pytest.mark.parametrize("n,hi", META, ids=["n%d_M%d" % t for t in META])
def test_comm_nested_in_min(n, hi):
    vs = comm_vars(n, "abc")
    prev = set(itermonomials(vs, hi, 0))
    for lo in range(1, hi + 1):
        cur = set(itermonomials(vs, hi, lo))
        assert cur < prev, lo
        prev = cur


@pytest.mark.parametrize("n,lo", [(2, 2), (3, 2), (3, 3), (4, 2)],
                         ids=["n2_m2", "n3_m2", "n3_m3", "n4_m2"])
def test_comm_monotone_in_max(n, lo):
    vs = comm_vars(n)
    prev = set(itermonomials(vs, lo, lo))
    for hi in range(lo + 1, lo + 3):
        cur = set(itermonomials(vs, hi, lo))
        assert prev < cur
        assert {t for t in cur if total_degree(t) <= hi - 1} == prev
        prev = cur


def test_homogeneous_closed_under_variable_swap():
    x, y, z = symbols("x y z")
    res = set(itermonomials([x, y, z], 4, 4))
    swapped = {t.xreplace({x: y, y: z, z: x}) for t in res}
    assert swapped == res
    assert len(res) == 15


# ---------------------------------------------------------- zero / equal

@pytest.mark.parametrize("n,hi", [(1, 3), (2, 3), (3, 2), (3, 4), (4, 3)],
                         ids=["n1_M3", "n2_M3", "n3_M2", "n3_M4", "n4_M3"])
def test_explicit_zero_min_equals_default(n, hi):
    vs = comm_vars(n)
    assert set(itermonomials(vs, hi, 0)) == set(itermonomials(vs, hi)) == \
        expected_comm(vs, hi, 0)
    assert set(itermonomials(vs, hi, None)) == expected_comm(vs, hi, 0)


@pytest.mark.parametrize("n,hi", [(1, 3), (2, 3), (3, 3), (3, 5), (4, 2)],
                         ids=["n1_M3", "n2_M3", "n3_M3", "n3_M5", "n4_M2"])
def test_min_one_drops_only_constant(n, hi):
    vs = comm_vars(n, "abc")
    full = set(itermonomials(vs, hi))
    assert S.One in full
    assert set(itermonomials(vs, hi, 1)) == full - {S.One}


@pytest.mark.parametrize("n", [1, 2, 3, 4], ids=["n1", "n2", "n3", "n4"])
def test_zero_zero_is_one(n):
    vs = comm_vars(n)
    assert list(itermonomials(vs, 0, 0)) == [S.One]
    assert list(itermonomials(vs, 0)) == [S.One]


@pytest.mark.parametrize("n,hi,lo", [(1, 0, 1), (2, 2, 3), (3, 3, 4),
                                     (3, 1, 5), (2, 0, 2)],
                         ids=["n1_M0_m1", "n2_M2_m3", "n3_M3_m4", "n3_M1_m5",
                              "n2_M0_m2"])
def test_min_above_max_is_empty(n, hi, lo):
    vs = comm_vars(n)
    assert list(itermonomials(vs, hi, lo)) == []


@pytest.mark.parametrize("hi,lo", [(1, 1), (2, 1), (4, 2), (5, 5), (6, 3)],
                         ids=["M1_m1", "M2_m1", "M4_m2", "M5_m5", "M6_m3"])
def test_single_variable(hi, lo):
    t = Symbol("t")
    assert set(itermonomials([t], hi, lo)) == {t**k for k in range(lo, hi + 1)}


# --------------------------------------------------------- non-commutative

NC_GRID = [
    (2, 1, 1), (2, 2, 1), (2, 2, 2), (2, 3, 2), (2, 3, 3), (2, 4, 3),
    (2, 4, 4), (2, 5, 4),
    (3, 2, 1), (3, 2, 2), (3, 3, 2), (3, 3, 3), (3, 4, 3), (3, 4, 4),
    (4, 2, 2), (4, 3, 3),
    (1, 3, 2), (1, 4, 4),
]


@pytest.mark.parametrize("n,hi,lo", NC_GRID,
                         ids=["n%d_M%d_m%d" % t for t in NC_GRID])
def test_nc_exact_set(n, hi, lo):
    vs = nc_vars(n)
    res = got(vs, hi, lo)
    assert res == expected_words(vs, hi, lo)
    assert len(res) == sum(n**d for d in range(lo, hi + 1))


@pytest.mark.parametrize("n,hi,lo", NC_GRID,
                         ids=["n%d_M%d_m%d" % t for t in NC_GRID])
def test_nc_degrees_in_bounds(n, hi, lo):
    vs = nc_vars(n, "Q")
    res = list(itermonomials(vs, hi, lo))
    assert res
    for t in res:
        assert lo <= total_degree(t) <= hi, t


def test_nc_explicit_degree_two():
    a, b = symbols("a b", commutative=False)
    assert set(itermonomials([a, b], 2, 2)) == {a**2, b**2, a*b, b*a}
    assert set(itermonomials([a, b], 2, 1)) == {a, b, a**2, b**2, a*b, b*a}


def test_nc_explicit_degree_three():
    a, b = symbols("a b", commutative=False)
    assert set(itermonomials([a, b], 3, 3)) == {
        a**3, b**3, a**2*b, a*b*a, b*a**2, b**2*a, b*a*b, a*b**2}
    res = set(itermonomials([a, b], 4, 3))
    assert len(res) == 8 + 16
    assert a*b*a*b in res and b*a*b*a in res and a*b**2*a in res
    assert a*b not in res and a**2 not in res


MIXED_GRID = [
    # (n commutative, n non-commutative, max, min)
    (1, 1, 2, 2), (1, 1, 3, 2), (1, 2, 2, 1), (1, 2, 2, 2), (1, 2, 3, 2),
    (1, 2, 3, 3), (2, 1, 3, 3), (2, 1, 4, 3), (2, 2, 2, 2), (2, 2, 3, 2),
    (2, 2, 3, 3), (1, 2, 4, 4), (3, 1, 3, 2),
]


@pytest.mark.parametrize("nc_first", [False, True], ids=["cfirst", "ncfirst"])
@pytest.mark.parametrize("c,k,hi,lo", MIXED_GRID,
                         ids=["c%d_k%d_M%d_m%d" % t for t in MIXED_GRID])
def test_mixed_exact_set(c, k, hi, lo, nc_first):
    cs, ns = comm_vars(c, "abc"), nc_vars(k, "N")
    vs = ns + cs if nc_first else cs + ns
    assert got(vs, hi, lo) == expected_words(vs, hi, lo)


def test_mixed_docstring_shape():
    from sympy.abc import x
    a, b = symbols("a, b", commutative=False)
    assert set(itermonomials([a, b, x], 2, 2)) == {
        a**2, b**2, x**2, a*b, b*a, x*a, x*b}
    assert set(itermonomials([a, b, x], 2, 1)) == {
        a, a**2, b, b**2, x, x**2, a*b, b*a, x*a, x*b}


@pytest.mark.parametrize("n,hi", [(2, 3), (2, 4), (3, 3)],
                         ids=["n2_M3", "n2_M4", "n3_M3"])
def test_nc_min_filters_default(n, hi):
    vs = nc_vars(n, "W")
    full = set(itermonomials(vs, hi))
    assert full == expected_words(vs, hi, 0)
    for lo in range(hi + 1):
        assert set(itermonomials(vs, hi, lo)) == \
            {t for t in full if total_degree(t) >= lo}, lo


@pytest.mark.parametrize("n,hi,lo", [(2, 2, 3), (3, 1, 2), (2, 0, 1)],
                         ids=["n2_M2_m3", "n3_M1_m2", "n2_M0_m1"])
def test_nc_min_above_max_is_empty(n, hi, lo):
    assert list(itermonomials(nc_vars(n), hi, lo)) == []


# ------------------------------------------------ how the result is consumed

def test_consume_with_next():
    vs = comm_vars(3)
    it = iter(itermonomials(vs, 3, 3))
    out = []
    while True:
        try:
            out.append(next(it))
        except StopIteration:
            break
    assert set(out) == expected_comm(vs, 3, 3)
    assert len(out) == 10


def test_consume_for_loop_and_comprehension():
    vs = comm_vars(3, "abc")
    acc = []
    for t in itermonomials(vs, 4, 3):
        acc.append(t)
    assert set(acc) == expected_comm(vs, 4, 3)
    assert {t for t in itermonomials(vs, 4, 3)} == set(acc)
    assert set(tuple(itermonomials(vs, 4, 3))) == set(acc)
    assert set(sorted(itermonomials(vs, 4, 3), key=str)) == set(acc)


def test_no_duplicates_yielded():
    vs = comm_vars(3)
    for hi, lo in [(3, 3), (4, 2), (3, 0)]:
        res = list(itermonomials(vs, hi, lo))
        assert len(res) == len(set(res)), (hi, lo)
    ns = nc_vars(2)
    res = list(itermonomials(ns, 3, 2))
    assert len(res) == len(set(res))


def test_repeated_calls_stable():
    vs = comm_vars(3)
    want = expected_comm(vs, 3, 3)
    for _ in range(4):
        assert set(itermonomials(vs, 3, 3)) == want


def test_call_sequence_independent():
    x, y, z = symbols("x y z")
    a, b = symbols("a b", commutative=False)
    calls = [([x, y], 3, 3), ([x, y, z], 3, 3), ([x, y, z], 4, 2),
             ([a, b], 3, 2), ([x, y, z], 3, None), ([x, a, b], 3, 3),
             ([x, y, z], 2, 2), ([x, y, z], 3, 3), ([y, z], 5, 4)]
    for order in (calls, calls[::-1], calls[1::2] + calls[::2]):
        for vs, hi, lo in order:
            lo_ = 0 if lo is None else lo
            assert got(vs, hi, lo) == expected_words(vs, hi, lo_), (vs, hi, lo)


def test_interleaved_generators():
    vs = comm_vars(3)
    ns = nc_vars(2)
    g1 = iter(itermonomials(vs, 3, 3))
    g2 = iter(itermonomials(vs, 4, 2))
    g3 = iter(itermonomials(ns, 3, 2))
    outs = [[], [], []]
    gens = [g1, g2, g3]
    live = [True, True, True]
    while any(live):
        for k in range(3):
            if live[k]:
                try:
                    outs[k].append(next(gens[k]))
                except StopIteration:
                    live[k] = False
    assert set(outs[0]) == expected_comm(vs, 3, 3)
    assert set(outs[1]) == expected_comm(vs, 4, 2)
    assert set(outs[2]) == expected_words(ns, 3, 2)


def test_fresh_symbols_same_names():
    v1 = [Symbol("x"), Symbol("y"), Symbol("z")]
    r1 = set(itermonomials(v1, 3, 3))
    v2 = [Symbol("x"), Symbol("y"), Symbol("z")]
    r2 = set(itermonomials(v2, 3, 3))
    assert r1 == r2 == expected_comm(v1, 3, 3)
    # same names but different assumptions are different symbols
    v3 = [Symbol("x", positive=True), Symbol("y", positive=True),
          Symbol("z", positive=True)]
    assert set(itermonomials(v3, 3, 3)) == expected_comm(v3, 3, 3)


def test_seeded_random_cases():
    import random
    rng = random.Random(21845)
    for _ in range(25):
        n = rng.randint(1, 4)
        hi = rng.randint(1, 5 if n < 4 else 4)
        lo = rng.randint(0, hi)
        names = rng.sample(["u", "v", "w", "k", "s", "tt", "q1", "zeta"], n)
        vs = [Symbol(s) for s in names]
        assert got(vs, hi, lo) == expected_comm(vs, hi, lo), (names, hi, lo)


def test_seeded_random_cases_nc():
    import random
    rng = random.Random(54812)
    for _ in range(15):
        n = rng.randint(1, 3)
        hi = rng.randint(1, 4 if n < 3 else 3)
        lo = rng.randint(0, hi)
        kinds = [rng.random() < 0.7 for _ in range(n)]
        vs = [Symbol("g%d" % k, commutative=not nc)
              for k, nc in enumerate(kinds)]
        assert got(vs, hi, lo) == expected_words(vs, hi, lo), (kinds, hi, lo)


# ------------------------------------------------------ regression guards

REG = [(1, 4), (2, 2), (2, 4), (3, 3), (4, 3), (5, 2)]


@pytest.mark.parametrize("n,hi", REG, ids=["n%d_M%d" % t for t in REG])
def test_reg_default_min_commutative(n, hi):
    vs = comm_vars(n)
    res = list(itermonomials(vs, hi))
    assert set(res) == expected_comm(vs, hi, 0)
    assert len(res) == _binom(n + hi, hi)


@pytest.mark.parametrize("n,hi", [(2, 2), (2, 3), (3, 2), (3, 3)],
                         ids=["n2_M2", "n2_M3", "n3_M2", "n3_M3"])
def test_reg_default_min_noncommutative(n, hi):
    vs = nc_vars(n)
    assert set(itermonomials(vs, hi)) == expected_words(vs, hi, 0)


def test_reg_no_variables():
    assert set(itermonomials([], 0)) == {S.One}
    assert set(itermonomials([], 2)) == {S.One}
    assert set(itermonomials([], 2, 0)) == {S.One}
    assert set(itermonomials([], 0, 2)) == set()


def test_reg_negative_max_raises():
    x, y = symbols("x y")
    with pytest.raises(ValueError):
        set(itermonomials([x, y], -1))


DL = [((2, 4), (1, 2)), ((1, 2), (1, 1)), ((2, 2), (0, 0)), ((3, 1), (2, 1)),
      ((0, 2), (0, 1))]


@pytest.mark.parametrize("hi,lo", DL,
                         ids=["%d%d_%d%d" % (h + l) for h, l in DL])
def test_reg_degree_list_mode(hi, lo):
    x, y = symbols("x y")
    want = {x**i * y**j for i in range(lo[0], hi[0] + 1)
            for j in range(lo[1], hi[1] + 1)}
    assert set(itermonomials([x, y], list(hi), list(lo))) == want


def test_reg_degree_list_three_vars_default_min():
    x, y, z = symbols("x y z")
    want = {x**i * y**j * z**k for i in range(2) for j in range(3)
            for k in range(2)}
    assert set(itermonomials([x, y, z], [1, 2, 1])) == want


def test_reg_degree_list_errors():
    x, y = symbols("x y")
    with pytest.raises(ValueError):
        set(itermonomials([x, y], [1, 2], [1, 2, 3]))
    with pytest.raises(ValueError):
        set(itermonomials([x, y], [0, 1], [1, 2]))
    with pytest.raises(ValueError):
        set(itermonomials([x, y], [1, 2], [1, -1]))


def test_reg_monomial_count_agrees():
    from sympy.polys.monomials import monomial_count
    vs = comm_vars(3)
    assert monomial_count(3, 4) == len(set(itermonomials(vs, 4))) == 35
    assert len(set(itermonomials(vs, 4, 4))) == \
        monomial_count(3, 4) - monomial_count(3, 3)


# =====================================================================
# Round 2: the result depends only on the integer VALUES of the bounds,
# never on which integer type carries them.  (All of these bound kinds
# already work for the default-min case on the unfixed library.)
# =====================================================================

class _MyInt(int):
    """A plain subclass of int."""


def _b_int(k):
    return int(k)


def _b_sub(k):
    return _MyInt(k)


def _b_Integer(k):
    return sympy.Integer(k)


def _b_S(k):
    return S(k)


def _b_sympify_str(k):
    return sympy.sympify(str(k))


def _b_arith(k):
    # an Integer produced by arithmetic rather than constructed directly
    return (sympy.Integer(2 * k) + 2) / 2 - 1


def _b_len(k):
    return len("a" * k)


BOUND_KINDS = {
    "int": _b_int, "sub": _b_sub, "Integer": _b_Integer, "S": _b_S,
    "sstr": _b_sympify_str, "arith": _b_arith, "len": _b_len,
}
# (kind of max, kind of min): same kind on both sides and mixed pairs
KIND_PAIRS = [
    ("Integer", "Integer"), ("S", "S"), ("sub", "sub"), ("sstr", "sstr"),
    ("arith", "arith"), ("len", "len"),
    ("int", "Integer"), ("Integer", "int"), ("int", "sub"), ("sub", "int"),
    ("sub", "Integer"), ("Integer", "sub"), ("S", "int"), ("int", "arith"),
]
TYPE_CASES = [(2, 3, 3), (3, 3, 3), (3, 4, 2), (3, 4, 3), (4, 3, 2),
              (2, 5, 4)]
TYPE_PARAMS = [(a, b, n, hi, lo) for (a, b) in KIND_PAIRS
               for (n, hi, lo) in TYPE_CASES]
TYPE_IDS = ["%s_%s_n%d_M%d_m%d" % t for t in TYPE_PARAMS]


def test_bound_kinds_are_integers():
    """Sanity of the fixtures themselves (independent of the library)."""
    for name, mk in BOUND_KINDS.items():
        for k in range(0, 6):
            v = mk(k)
            assert v == k and int(v) == k, (name, k)


@pytest.mark.parametrize("a,b,n,hi,lo", TYPE_PARAMS, ids=TYPE_IDS)
def test_bound_type_comm(a, b, n, hi, lo):
    vs = comm_vars(n)
    res = set(itermonomials(vs, BOUND_KINDS[a](hi), BOUND_KINDS[b](lo)))
    assert res == expected_comm(vs, hi, lo)


NC_TYPE_CASES = [(2, 2, 2), (2, 3, 2), (2, 4, 3), (3, 2, 2), (3, 3, 3)]
NC_TYPE_PARAMS = [(a, b, n, hi, lo) for (a, b) in KIND_PAIRS
                  for (n, hi, lo) in NC_TYPE_CASES]


@pytest.mark.parametrize("a,b,n,hi,lo", NC_TYPE_PARAMS,
                         ids=["%s_%s_n%d_M%d_m%d" % t for t in NC_TYPE_PARAMS])
def test_bound_type_nc(a, b, n, hi, lo):
    vs = nc_vars(n)
    res = set(itermonomials(vs, BOUND_KINDS[a](hi), BOUND_KINDS[b](lo)))
    assert res == expected_words(vs, hi, lo)


MIX_TYPE_CASES = [(1, 2, 2, 2), (1, 2, 3, 2), (2, 1, 3, 3), (2, 2, 3, 2)]
MIX_TYPE_PARAMS = [(a, b) + t for (a, b) in KIND_PAIRS for t in MIX_TYPE_CASES]


@pytest.mark.parametrize("a,b,c,k,hi,lo", MIX_TYPE_PARAMS,
                         ids=["%s_%s_c%d_k%d_M%d_m%d" % t
                              for t in MIX_TYPE_PARAMS])
def test_bound_type_mixed_vars(a, b, c, k, hi, lo):
    vs = comm_vars(c, "abc") + nc_vars(k, "N")
    res = set(itermonomials(vs, BOUND_KINDS[a](hi), BOUND_KINDS[b](lo)))
    assert res == expected_words(vs, hi, lo)


@pytest.mark.parametrize("a,b", KIND_PAIRS,
                         ids=["%s_%s" % p for p in KIND_PAIRS])
def test_bound_type_issue_example(a, b):
    x1, x2, x3 = symbols("x1, x2, x3")
    res = set(itermonomials([x1, x2, x3], BOUND_KINDS[a](3),
                            min_degrees=BOUND_KINDS[b](3)))
    assert x1*x2**2 in res and x2*x3**2 in res and x1*x2*x3 in res
    assert len(res) == 10
    res = set(itermonomials([x1, x2, x3], BOUND_KINDS[a](4),
                            min_degrees=BOUND_KINDS[b](3)))
    assert len(res) == 25 and x1*x2*x3**2 in res and x1*x2 not in res


@pytest.mark.parametrize("a,b", KIND_PAIRS,
                         ids=["%s_%s" % p for p in KIND_PAIRS])
def test_bound_type_same_as_plain_int(a, b):
    """Metamorphic: any integer type gives what plain ints give."""
    cs = comm_vars(3, "greek")
    ns = nc_vars(2, "T")
    for vs in (cs, ns, cs[:1] + ns):
        for hi in range(0, 4):
            for lo in range(0, hi + 2):
                plain = set(itermonomials(vs, hi, lo))
                other = set(itermonomials(vs, BOUND_KINDS[a](hi),
                                          BOUND_KINDS[b](lo)))
                assert other == plain, (vs, hi, lo)


@pytest.mark.parametrize("a,b", KIND_PAIRS,
                         ids=["%s_%s" % p for p in KIND_PAIRS])
def test_bound_type_min_filters_default(a, b):
    """(V, M, m) == default result filtered by degree, for typed bounds."""
    for vs in (comm_vars(3), nc_vars(2)):
        for hi in (3, 4):
            full = set(itermonomials(vs, BOUND_KINDS[a](hi)))
            assert full == expected_words(vs, hi, 0)
            for lo in range(hi + 1):
                res = set(itermonomials(vs, BOUND_KINDS[a](hi),
                                        BOUND_KINDS[b](lo)))
                assert res == {t for t in full if total_degree(t) >= lo}, \
                    (hi, lo)


@pytest.mark.parametrize("kind", sorted(BOUND_KINDS),
                         ids=sorted(BOUND_KINDS))
def test_bound_type_edges(kind):
    mk = BOUND_KINDS[kind]
    vs = comm_vars(3)
    assert list(itermonomials(vs, mk(0), mk(0))) == [S.One]
    assert list(itermonomials(vs, mk(2), mk(3))) == []
    assert set(itermonomials(vs, mk(3), mk(0))) == expected_comm(vs, 3, 0)
    assert set(itermonomials(vs, mk(3), mk(1))) == expected_comm(vs, 3, 1)
    assert set(itermonomials(vs[:1], mk(4), mk(2))) == \
        {vs[0]**2, vs[0]**3, vs[0]**4}


@pytest.mark.parametrize("kind", sorted(BOUND_KINDS),
                         ids=sorted(BOUND_KINDS))
def test_reg_bound_type_default_min(kind):
    """Works before the fix: typed max with the default min."""
    mk = BOUND_KINDS[kind]
    vs = comm_vars(3)
    ns = nc_vars(2)
    assert set(itermonomials(vs, mk(3))) == expected_comm(vs, 3, 0)
    assert set(itermonomials(ns, mk(3))) == expected_words(ns, 3, 0)
    assert set(itermonomials(vs, mk(0))) == {S.One}


def test_bound_type_seeded_random():
    import random
    rng = random.Random(77123)
    kinds = sorted(BOUND_KINDS)
    for _ in range(40):
        n = rng.randint(1, 3)
        hi = rng.randint(1, 4)
        lo = rng.randint(0, hi)
        a, b = rng.choice(kinds), rng.choice(kinds)
        nc = rng.random() < 0.4
        vs = [Symbol("h%d" % k, commutative=not (nc and k % 2 == 0))
              for k in range(n)]
        res = set(itermonomials(vs, BOUND_KINDS[a](hi), BOUND_KINDS[b](lo)))
        assert res == expected_words(vs, hi, lo), (a, b, n, hi, lo, nc)


def test_bounds_computed_from_expressions():
    """Bounds as they arise in real use: degrees taken from polynomials."""
    x, y, z = symbols("x y z")
    p = Poly(x**2*y + z**3 + 1, x, y, z)
    d = p.total_degree()
    assert set(itermonomials([x, y, z], d, d)) == expected_comm([x, y, z], 3, 3)
    e = sympy.degree(x**3 + x, x)
    assert set(itermonomials([x, y, z], e, e)) == expected_comm([x, y, z], 3, 3)
    assert set(itermonomials([x, y, z], e + 1, e - 1)) == \
        expected_comm([x, y, z], 4, 2)
    k = sympy.binomial(4, 1) - 1
    assert set(itermonomials([x, y], k + 1, k)) == expected_comm([x, y], 4, 3)
