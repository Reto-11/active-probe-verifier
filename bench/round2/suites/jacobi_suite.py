import numpy as np
import pytest
from numpy.testing import assert_allclose

from jacobi import jacobi


# ----------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------
def start_step(x0, a=0.25):
    """Initial step that jacobi uses for the point x0 (default step)."""
    return a * abs(x0) if x0 != 0 else a


def make_poly(g, h0, x0=0.0):
    """
    Function with true derivative 1 at x0 whose central difference with step h is
    exactly 1 + sum_{k=1..g} (-1)^k (h/h0)^(2k), i.e. a polynomial of degree g in h^2.
    """

    def p(x):
        u = x - x0
        s = u
        for k in range(1, g + 1):
            s = s + (-1) ** k * (u / h0) ** (2 * k) * u
        return s

    return p


class Counted:
    def __init__(self, fn):
        self.fn = fn
        self.n = 0

    def __call__(self, *args):
        self.n += 1
        return self.fn(*args)


def issue_fn(x):
    return np.array([x - 20.16 * x**3 + 256 * x**5, 3 * x])


def issue_single(x):
    return x - 20.16 * x**3 + 256 * x**5


# ----------------------------------------------------------------------------
# reported case and simple variations
# ----------------------------------------------------------------------------
@pytest.mark.parametrize("x", [0.0, 0, np.array(0.0)])
def test_reported_case_scalar_x_forms(x):
    d, e = jacobi(issue_fn, x)
    assert d.shape == (2,)
    assert e.shape == (2,)
    assert_allclose(d, [1.0, 3.0], rtol=1e-7)
    assert np.all(e < 1e-6)


def test_reported_case_single_number_output():
    d, e = jacobi(issue_single, 0.0)
    assert np.shape(d) == ()
    assert_allclose(d, 1.0, rtol=1e-7)
    assert e < 1e-6


def test_reported_case_array_x_of_length_one():
    def f(x):
        return np.array([issue_single(x[0]), 3 * x[0]])

    d, e = jacobi(f, np.array([0.0]))
    assert d.shape == (2, 1)
    assert_allclose(d[:, 0], [1.0, 3.0], rtol=1e-7)
    assert np.all(e < 1e-6)


@pytest.mark.parametrize("s", [1e-9, 1e6])
def test_reported_case_scaled_outputs(s):
    d, e = jacobi(lambda x: s * issue_fn(x), 0.0)
    assert_allclose(d, s * np.array([1.0, 3.0]), rtol=1e-7)
    assert np.all(e < 1e-6 * s)


# ----------------------------------------------------------------------------
# maxgrad given by the caller
# ----------------------------------------------------------------------------
@pytest.mark.parametrize(
    "g,x0",
    [(1, 0.0), (2, 0.0), (3, 0.0), (5, 0.0), (3, 2.0), (4, 2.0), (3, -3.0)],
)
def test_polynomial_of_degree_maxgrad_is_resolved(g, x0):
    h0 = start_step(x0)
    p = make_poly(g, h0, x0)

    def fv(x):
        return np.array([p(x), 3 * (x - x0)])

    d, e = jacobi(fv, x0, maxgrad=g)
    assert_allclose(d, [1.0, 3.0], rtol=1e-6)
    assert np.all(e < 1e-5)

    d, e = jacobi(p, x0, maxgrad=g)
    assert_allclose(d, 1.0, rtol=1e-6)
    assert e < 1e-5


@pytest.mark.parametrize("g,mg", [(1, 3), (2, 4), (3, 5)])
def test_maxgrad_larger_than_needed(g, mg):
    p = make_poly(g, 0.25)

    def fv(x):
        return np.array([p(x), 3 * x])

    d, e = jacobi(fv, 0.0, maxgrad=mg)
    assert_allclose(d, [1.0, 3.0], rtol=1e-6)
    assert np.all(e < 1e-5)


@pytest.mark.parametrize(
    "step,x0", [((0.1, 0.5), 1.0), ((0.2, 0.7), 1.0), ((0.1, 0.5), 0.0)]
)
def test_custom_step(step, x0):
    h0 = step[0] * abs(x0) if x0 != 0 else step[0]
    p = make_poly(3, h0, x0)

    def fv(x):
        return np.array([p(x), 3 * (x - x0)])

    d, e = jacobi(fv, x0, step=step)
    assert_allclose(d, [1.0, 3.0], rtol=1e-6)
    assert np.all(e < 1e-5)


def test_maxgrad_zero_works():
    def f(x):
        return np.array([3 * x, 5.0 + 2 * x])

    d, e = jacobi(f, 1.0, maxgrad=0)
    assert_allclose(d, [3.0, 2.0], rtol=1e-8)
    assert np.all(np.isfinite(e))


# ----------------------------------------------------------------------------
# one-sided derivatives, explicit and automatic
# ----------------------------------------------------------------------------
def make_onesided(direction, x0, h0, vector):
    c = 1.0 / (2.0 * h0**2)

    def f(x):
        u = x - x0
        if direction * u < 0:
            return np.array([np.nan, np.nan]) if vector else np.nan
        v = u + c * u**3
        return np.array([v, 3 * u]) if vector else v

    return f


@pytest.mark.parametrize(
    "direction,method,x0",
    [
        (1, None, 0.0),
        (-1, None, 0.0),
        (1, 1, 0.0),
        (-1, -1, 0.0),
        (1, None, 2.0),
        (-1, None, 2.0),
    ],
)
def test_one_sided_derivatives(direction, method, x0):
    h0 = start_step(x0)
    fvec = make_onesided(direction, x0, h0, True)
    d, e = jacobi(fvec, x0, method=method)
    assert_allclose(d, [1.0, 3.0], rtol=1e-6)
    assert np.all(e < 1e-5)

    fsingle = make_onesided(direction, x0, h0, False)
    d, e = jacobi(fsingle, x0, method=method)
    assert_allclose(d, 1.0, rtol=1e-6)
    assert e < 1e-5


# ----------------------------------------------------------------------------
# arrays x, mask, diagonal
# ----------------------------------------------------------------------------
def test_jacobian_array_x():
    p = make_poly(3, 0.25)

    def f(x):
        return np.array([p(x[0]), p(x[1]) + 2 * p(x[2]), 3 * x[0] - x[2]])

    d, e = jacobi(f, np.zeros(3))
    expected = np.array([[1, 0, 0], [0, 1, 2], [3, 0, -1]], dtype=float)
    assert d.shape == (3, 3)
    assert_allclose(d, expected, rtol=1e-6, atol=1e-7)
    assert np.all(e < 1e-5)


def test_jacobian_with_mask():
    p = make_poly(3, 0.25)

    def f(x):
        return np.array([p(x[0]), p(x[1]) + 2 * p(x[2]), 3 * x[0] - x[2]])

    mask = np.array([True, False, True])
    d, e = jacobi(f, np.zeros(3), mask=mask)
    expected = np.array([[1, 0, 0], [0, 0, 2], [3, 0, -1]], dtype=float)
    assert_allclose(d, expected, rtol=1e-6, atol=1e-7)
    assert np.all(d[:, 1] == 0)
    assert np.all(e[:, 1] == 0)
    assert np.all(e < 1e-5)


def test_jacobian_many_inputs_elementwise():
    p = make_poly(3, 0.25)
    scales = np.linspace(1.0, 12.0, 12)

    def f(x):
        return scales * p(x)

    d, e = jacobi(f, np.zeros(12))
    assert d.shape == (12, 12)
    assert_allclose(d, np.diag(scales), rtol=1e-6, atol=1e-8)
    assert np.all(e < 1e-5 * 12)


def test_diagonal_many_outputs_with_varied_magnitude():
    n = 200
    xc = np.linspace(-2, 3, n)
    scales = 10 ** np.linspace(-6, 6, n)
    p = make_poly(3, 0.25)

    def f(z):
        return scales * p(z - xc)

    d, e = jacobi(f, xc, diagonal=True)
    assert d.shape == (n,)
    assert_allclose(d, scales, rtol=1e-6)
    assert np.all(e <= 1e-5 * scales)


def test_diagonal_2d_with_mask():
    x = np.linspace(-1, 1, 6).reshape(2, 3)
    mask = np.array([[True, False, True], [True, True, False]])
    scales = np.arange(1, 7, dtype=float).reshape(2, 3)
    p = make_poly(3, 0.25)

    def f(z):
        return scales * p(z - x)

    d, e = jacobi(f, x, diagonal=True, mask=mask)
    assert d.shape == (2, 3)
    assert_allclose(d, np.where(mask, scales, 0.0), rtol=1e-6, atol=1e-12)
    assert np.all(e[~mask] == 0)
    assert np.all(e[mask] < 1e-5 * 6)


# ----------------------------------------------------------------------------
# output shapes, magnitudes, independence of outputs
# ----------------------------------------------------------------------------
def test_mixed_magnitudes_in_one_call():
    p = make_poly(3, 0.25)

    def f(x):
        return np.array([1e-12 * p(x), 1e12 * p(x), p(x)])

    d, e = jacobi(f, 0.0)
    expected = np.array([1e-12, 1e12, 1.0])
    assert_allclose(d, expected, rtol=1e-6)
    assert np.all(e <= 1e-5 * expected)


def test_three_dimensional_output():
    scales = np.logspace(-3, 3, 12) * (-1.0) ** np.arange(12)
    scales = scales.reshape(2, 3, 2)
    p = make_poly(3, 0.25)

    def f(x):
        return scales * p(x)

    d, e = jacobi(f, 0.0)
    assert d.shape == (2, 3, 2)
    assert e.shape == (2, 3, 2)
    assert_allclose(d, scales, rtol=1e-6)
    assert np.all(e <= 1e-5 * np.abs(scales))


def test_outputs_are_independent_of_each_other():
    funcs = [
        issue_single,
        lambda x: 3 * x,
        lambda x: 5.0 + 0 * x,
        np.exp,
        np.cos,
        make_poly(3, 0.1),
        make_poly(2, 1.0),
    ]
    expected = [1.0, 3.0, 0.0, 1.0, 0.0, 1.0, 1.0]

    def joint(x):
        return np.array([g(x) for g in funcs])

    dj, ej = jacobi(joint, 0.0)
    assert np.all(np.isfinite(ej))
    for i, g in enumerate(funcs):
        ds, es = jacobi(g, 0.0)
        assert np.isfinite(es)
        assert_allclose(dj[i], ds, rtol=1e-6, atol=1e-8)
        assert_allclose(dj[i], expected[i], rtol=1e-6, atol=1e-6)
    assert np.all(ej < 1e-5)


def test_polynomials_with_different_coefficient_scales():
    for g in (1, 2, 3):
        hs = [0.05, 0.1, 0.4, 1.0, 3.0]

        def f(x, g=g):
            return np.array([make_poly(g, h)(x) for h in hs])

        d, e = jacobi(f, 0.0, maxgrad=g)
        assert_allclose(d, np.ones(len(hs)), rtol=1e-5)
        assert np.all(e < 1e-4)


# ----------------------------------------------------------------------------
# best pair is kept, maxiter is a hard limit, no needless calls
# ----------------------------------------------------------------------------
@pytest.mark.parametrize(
    "fn",
    [
        lambda x: np.array(
            [make_poly(3, 0.25)(x), np.sin(x), np.exp(x), 3 * x]
        ),
        np.sin,
    ],
)
def test_error_never_gets_worse_with_more_iterations(fn):
    prev = None
    for m in range(1, 15):
        d, e = jacobi(fn, 0.7, maxiter=m)
        assert np.all(np.isfinite(d))
        assert not np.any(np.isnan(e))
        if prev is not None:
            assert np.all(e <= prev * (1 + 1e-9) + 1e-300)
        prev = e


@pytest.mark.parametrize("m", [1, 3, 5])
def test_maxiter_is_hard_limit(m):
    p = make_poly(3, 0.25)

    def fv(x):
        return np.array([p(x), 3 * x])

    c = Counted(fv)
    d, e = jacobi(c, 0.0, method=0, maxiter=m, maxgrad=3)
    assert c.n <= 2 * m
    assert np.all(np.isfinite(d))


def test_maxiter_is_hard_limit_one_sided():
    f = make_onesided(1, 0.0, 0.25, True)
    for m in (2, 3, 4):
        c = Counted(f)
        d, e = jacobi(c, 0.0, maxiter=m)
        assert c.n <= 2 * m + 2
        assert np.all(np.isfinite(d))


@pytest.mark.parametrize(
    "fn,x,truth",
    [(np.sin, 1.0, np.cos(1.0)), (make_poly(3, 0.25), 0.0, 1.0), (lambda x: x**2, 3.0, 6.0)],
)
def test_large_maxiter_does_not_cause_needless_calls(fn, x, truth):
    c = Counted(fn)
    d, e = jacobi(c, x, method=0, maxiter=100)
    assert c.n <= 100
    assert_allclose(d, truth, rtol=1e-6)


# ----------------------------------------------------------------------------
# rtol
# ----------------------------------------------------------------------------
def test_rtol_finishes_early_when_tolerance_met():
    c_rtol = Counted(np.sin)
    d, e = jacobi(c_rtol, 1.0, method=0, rtol=1e-3)
    c_full = Counted(np.sin)
    jacobi(c_full, 1.0, method=0)
    assert c_rtol.n < c_full.n
    assert e <= 1e-3 * abs(d) * (1 + 1e-9)
    assert_allclose(d, np.cos(1.0), rtol=1e-2)


def test_rtol_linear_function_needs_few_calls():
    c = Counted(lambda x: 3 * x)
    d, e = jacobi(c, 1.0, method=0, rtol=1e-3)
    assert c.n <= 6
    assert_allclose(d, 3.0, rtol=1e-9)


def test_rtol_outputs_not_meeting_tolerance_carry_on():
    rtol = 1e-8
    d, e = jacobi(issue_fn, 0.0, rtol=rtol)
    assert_allclose(d, [1.0, 3.0], rtol=1e-6)
    assert np.all(e <= rtol * np.abs(d) * (1 + 1e-9) + 1e-300)


# ----------------------------------------------------------------------------
# what must stay the same
# ----------------------------------------------------------------------------
@pytest.mark.parametrize(
    "fn,x,truth",
    [
        (np.sin, 1.3, np.cos(1.3)),
        (np.exp, 0.5, np.exp(0.5)),
        (lambda x: x**3, 2.0, 12.0),
        (np.log, 2.0, 0.5),
        (lambda x: np.array([np.sin(x), np.cos(x), np.exp(x)]), 0.4,
         np.array([np.cos(0.4), -np.sin(0.4), np.exp(0.4)])),
    ],
)
def test_accurate_functions_stay_accurate(fn, x, truth):
    d, e = jacobi(fn, x)
    assert_allclose(d, truth, rtol=1e-7)
    assert np.all(e >= 0)
    assert np.all(np.abs(d - truth) <= 100 * e + 1e-9)


def test_constant_function_has_zero_derivative():
    d, e = jacobi(lambda x: 5.0 + 0 * x, 0.3)
    assert abs(d) < 1e-9
    assert np.isfinite(e)


def test_extra_arguments_are_passed():
    p = make_poly(3, 0.25)

    def f(x, a, b):
        return a * np.array([p(x), x]) + b

    d, e = jacobi(f, 0.0, 2.0, 5.0)
    assert_allclose(d, [2.0, 2.0], rtol=1e-6)
    assert np.all(e < 1e-5)


def test_all_false_mask_returns_zeros():
    def f(x):
        return np.array([x[0], x[1], 2 * x[0]])

    d, e = jacobi(f, np.zeros(2), mask=np.array([False, False]))
    assert d.shape == (3, 2)
    assert np.all(d == 0)
    assert np.all(e == 0)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"maxiter": 0},
        {"maxgrad": -1},
        {"step": (0.6, 0.5)},
        {"method": 2},
        {"mask": np.array([1, 0])},
        {"mask": np.array([True])},
    ],
)
def test_invalid_arguments_still_raise(kwargs):
    with pytest.raises(ValueError):
        jacobi(lambda x: 2 * x, np.array([0.5, 1.0]), **kwargs)
