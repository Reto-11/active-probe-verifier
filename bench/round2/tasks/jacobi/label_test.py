import numpy as np
import pytest
from numpy.testing import assert_allclose

from jacobi import jacobi


def tricky(t, d=1.0, g=3, h0=0.25, r=0.25, delta=1e-7):
    """Odd polynomial in t with derivative d at t = 0.

    The central difference with step h is d + a * u + u**g with u = (h / h0)**2.
    The first two differences (u = 1 and u = r) agree up to delta, but are far from
    d. An extrapolation polynomial of degree g reproduces d up to rounding.
    """
    a = (delta - (1 - r**g)) / (1 - r)
    u = (t / h0) ** 2
    return t * (d + a * u + u**g)


def tricky_one_sided(t, d=1.0, h0=0.25, delta=1e-7):
    """Same idea for forward and backward differences with default steps."""
    r = 1.0 / 64
    a = ((1 - r**2) - delta) / (2 * (1 - r))
    u = (t / h0) ** 2
    return t * (d + a * u - u**2 / 14)


# --- s1: no early stop, for every output on its own


@pytest.mark.parametrize("g", [2, 3])
def test_s1_scalar_output(g):
    d, e = jacobi(lambda x: tricky(x, 1.5, g), 0.0)
    assert np.shape(d) == ()
    assert_allclose(d, 1.5, rtol=1e-7)
    assert e < 1e-6


@pytest.mark.parametrize("pos", [0, 2, 5])
def test_s1_position_among_easy_outputs(pos):
    def f(x):
        out = [3 * x, 0 * x + 7.0, np.sin(x), -2 * x, x + x**3]
        out.insert(pos, tricky(x, 1.5))
        return np.array(out)

    expected = [3.0, 0.0, 1.0, -2.0, 1.0]
    expected.insert(pos, 1.5)
    d, e = jacobi(f, 0.0)
    assert_allclose(d, expected, rtol=1e-7, atol=1e-9)
    assert np.all(e < 1e-6)


@pytest.mark.parametrize("n", [1, 200])
def test_s1_all_outputs_affected(n):
    expected = np.linspace(-3, 3, n)
    d, e = jacobi(lambda x: tricky(x, expected), 0.0)
    assert d.shape == (n,)
    assert_allclose(d, expected, atol=1e-7)
    assert np.all(e < 1e-6)


def test_s1_two_dimensional_output():
    def f(x):
        return np.array(
            [[tricky(x, 1.0), 2 * x, tricky(x, -4.0, 2)], [5 * x, tricky(x, 3.0), x]]
        )

    d, _ = jacobi(f, 0.0)
    assert_allclose(d, [[1.0, 2.0, -4.0], [5.0, 3.0, 1.0]], atol=1e-7)


def test_s1_list_output():
    d, _ = jacobi(lambda x: [2 * x, tricky(x, 3.0), tricky(x, -1.0, 2)], 0.0)
    assert_allclose(d, [2.0, 3.0, -1.0], atol=1e-7)


@pytest.mark.parametrize("a", [0.5, 1.0, 2.0, 12.0])
def test_s1_exponential_model(a):
    x = np.array([0.0, 1.41453733, 2.82907465, 4.24361198, 5.6581493, 7.07268663])
    d, _ = jacobi(lambda p: -np.expm1(-x / p), a)
    assert_allclose(d, -np.exp(-x / a) * x / a**2, rtol=1e-8, atol=1e-12)


# --- s2: the maxgrad of the caller counts


@pytest.mark.parametrize("maxgrad", [2, 3, 4])
def test_s2_maxgrad_scalar(maxgrad):
    d, _ = jacobi(lambda x: tricky(x, 2.0, maxgrad), 0.0, maxgrad=maxgrad)
    assert_allclose(d, 2.0, atol=1e-6)


@pytest.mark.parametrize("maxgrad", [2, 3, 4])
def test_s2_maxgrad_vector(maxgrad):
    def f(x):
        return np.array([4 * x, tricky(x, 2.0, maxgrad), tricky(x, -1.0, 2)])

    d, _ = jacobi(f, 0.0, maxgrad=maxgrad)
    assert_allclose(d, [4.0, 2.0, -1.0], atol=1e-6)


# --- s3: every way of calling


@pytest.mark.parametrize("x0", [2.0, -4.0])
def test_s3_nonzero_scalar_x(x0):
    h0 = 0.25 * abs(x0)
    d, _ = jacobi(lambda x: np.array([x, tricky(x - x0, 1.5, h0=h0)]), x0)
    assert_allclose(d, [1.0, 1.5], atol=1e-7)


def _two_args(x):
    return np.array(
        [
            tricky(x[0] - 2.0, 1.0, h0=0.5),
            tricky(x[1] + 4.0, -2.0, h0=1.0),
            3 * x[0] + x[1],
        ]
    )


def test_s3_array_x():
    d, _ = jacobi(_two_args, [2.0, -4.0])
    assert_allclose(d, [[1.0, 0.0], [0.0, -2.0], [3.0, 1.0]], atol=1e-7)


def test_s3_mask():
    d, _ = jacobi(_two_args, [2.0, -4.0], mask=np.array([False, True]))
    assert_allclose(d, [[0.0, 0.0], [0.0, -2.0], [0.0, 1.0]], atol=1e-7)


def test_s3_two_dimensional_x():
    x0 = np.array([[1.0, 2.0], [4.0, 8.0]])
    slope = np.array([[1.0, -2.0], [3.0, 0.5]])
    d, _ = jacobi(lambda x: tricky(x - x0, slope, h0=0.25 * x0), x0)
    expected = np.diag(slope.reshape(-1)).reshape(2, 2, 2, 2)
    assert_allclose(d, expected, atol=1e-7)


@pytest.mark.parametrize("masked", [False, True])
def test_s3_diagonal(masked):
    x0 = np.array([1.0, 2.0, 3.0])
    expected = np.array([1.0, -2.0, 4.0])
    mask = None
    if masked:
        mask = np.array([True, False, True])
    d, _ = jacobi(lambda x: tricky(x - x0, expected), x0, diagonal=True, mask=mask)
    if masked:
        expected = np.array([1.0, 0.0, 4.0])
    assert_allclose(d, expected, atol=1e-7)


def test_s3_custom_step():
    def f(x):
        return np.array([2 * x, tricky(x, 1.5, h0=0.4, r=0.3**2)])

    d, _ = jacobi(f, 0.0, step=(0.4, 0.3))
    assert_allclose(d, [2.0, 1.5], atol=1e-7)


@pytest.mark.parametrize("method", [-1, 1])
def test_s3_explicit_one_sided(method):
    d, _ = jacobi(
        lambda x: np.array([2 * x, tricky_one_sided(x, 1.5)]), 0.0, method=method
    )
    assert_allclose(d, [2.0, 1.5], atol=1e-6)


@pytest.mark.parametrize("side", [-1, 1])
def test_s3_auto_detected_one_sided(side):
    def f(x):
        y = np.array([2 * x, tricky_one_sided(x, 1.5)])
        return np.where(side * x >= 0, y, np.nan)

    d, _ = jacobi(f, 0.0)
    assert_allclose(d, [2.0, 1.5], atol=1e-6)


def test_s3_explicit_central():
    d, _ = jacobi(lambda x: np.array([2 * x, tricky(x, 1.5)]), 0.0, method=0)
    assert_allclose(d, [2.0, 1.5], atol=1e-7)


@pytest.mark.parametrize("scale", [1e-12, 1e12])
def test_s3_magnitude(scale):
    d, _ = jacobi(lambda x: scale * np.array([2 * x, tricky(x, 1.5)]), 0.0)
    assert_allclose(d / scale, [2.0, 1.5], atol=1e-7)


# --- s4: the best pair is returned


@pytest.mark.parametrize("maxiter", [3, 4])
def test_s4_worse_estimates_do_not_replace_better_ones(maxiter):
    def f(x):
        return np.array([tricky(x, 1.0), tricky(x, -2.0)])

    # the iterations after the first have larger error estimates
    d_ref, e_ref = jacobi(f, 0.0, maxiter=2)
    d, e = jacobi(f, 0.0, maxiter=maxiter)
    assert_allclose(d, d_ref, rtol=1e-6)
    assert_allclose(e, e_ref, rtol=1e-6)


def test_s4_error_never_grows_with_maxiter():
    def f(x):
        return np.array([tricky(x, 1.0), np.exp(x), tricky(x, 2.0, 2), np.sin(3 * x)])

    errors = [jacobi(f, 0.0, maxiter=n)[1] for n in range(2, 11)]
    for previous, current in zip(errors, errors[1:]):
        assert np.all(current <= previous * (1 + 1e-6) + 1e-14)


# --- s5: rtol and maxiter


def test_s5_rtol_met_early_finishes_output():
    def f(x):
        return np.array([tricky(x, 1.0), tricky(x, -2.0)])

    d_ref, e_ref = jacobi(f, 0.0, maxiter=2)
    d, e = jacobi(f, 0.0, rtol=0.1)
    assert_allclose(d, d_ref, rtol=1e-6)
    assert_allclose(e, e_ref, rtol=1e-6)


def test_s5_rtol_is_applied_per_output():
    def f(x):
        return np.array([tricky(x, 1.0, delta=1e-7), tricky(x, 1.0, delta=1e-3)])

    d_ref, e_ref = jacobi(f, 0.0, maxiter=2)
    d, e = jacobi(f, 0.0, rtol=1e-6)
    assert_allclose(d[0], d_ref[0], rtol=1e-6)
    assert_allclose(e[0], e_ref[0], rtol=1e-6)
    assert_allclose(d[1], 1.0, atol=1e-5)


def test_s5_rtol_not_met_carries_on():
    d, _ = jacobi(lambda x: np.array([2 * x, tricky(x, 1.0)]), 0.0, rtol=1e-10)
    assert_allclose(d, [2.0, 1.0], atol=1e-7)


@pytest.mark.parametrize("maxiter", [2, 3])
def test_s5_maxiter_is_hard_limit(maxiter):
    calls = []

    def f(x):
        calls.append(1)
        return np.array([tricky(x, 1.0), np.exp(x)])

    jacobi(f, 0.0, maxiter=maxiter)
    assert len(calls) <= 2 * maxiter + 1


# --- s6: what already worked


def test_s6_stops_when_no_longer_improving():
    calls = []

    def f(x):
        calls.append(1)
        return np.array([np.exp(x), np.sin(x)])

    d, _ = jacobi(f, 1.0, maxiter=50)
    assert_allclose(d, [np.exp(1.0), np.cos(1.0)], rtol=1e-8)
    assert len(calls) < 60


@pytest.mark.parametrize("maxgrad", [0, 1, 3])
def test_s6_simple_polynomials(maxgrad):
    d, _ = jacobi(
        lambda x: np.array([x**2, 5 * x, 0 * x + 1.0]), 3.0, maxgrad=maxgrad
    )
    assert_allclose(d, [6.0, 5.0, 0.0], atol=1e-8)
