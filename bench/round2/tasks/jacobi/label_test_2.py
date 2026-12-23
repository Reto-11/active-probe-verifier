import numpy as np
import pytest
from numpy.testing import assert_allclose

from jacobi import jacobi

A3 = -13.1249
A4 = -13.2812


def central_bad(x, x0=0.0, h0=0.25, scale=1.0):
    # central differences with step factor 0.5 give scale*(1 - 1.26 t**2 + t**4)
    t = (x - x0) / h0
    return scale * h0 * (t - 1.26 * t**3 + t**5)


def forward_bad(x, x0=0.0, h0=0.25, scale=1.0):
    # one-sided differences with step factor 0.125 give scale*(1 - 10.15 t**2 + 10 t**4)
    t = (x - x0) / h0
    return scale * h0 * (t + 5.075 * t**3 - (10.0 / 14.0) * t**5)


def forward_bad_half(x, x0=0.0, h0=0.25, scale=1.0):
    # one-sided differences with step factor 0.5 give scale*(1 - 1.26 t**2 + t**4)
    t = (x - x0) / h0
    return scale * h0 * (t + 0.63 * t**3 - t**5 / 14.0)


def cubic_bad(x, x0=0.0, h0=0.25, scale=1.0):
    # central: scale*(1 + A3 u + 10 u**3) with u = t**2, needs degree 3
    t = (x - x0) / h0
    return scale * h0 * (t + A3 * t**3 + 10.0 * t**7)


def quartic_bad(x, x0=0.0, h0=0.25, scale=1.0):
    # central: scale*(1 + A4 u + 10 u**4) with u = t**2, needs degree 4
    t = (x - x0) / h0
    return scale * h0 * (t + A4 * t**3 + 10.0 * t**9)


def cubic_d(t):
    return 1.0 + A3 * t**2 + 10.0 * t**6


def forward_d(t):
    return 1.0 - 10.15 * t**2 + 10.0 * t**4


class Counter:
    def __init__(self, fn):
        self.fn = fn
        self.n = 0

    def __call__(self, x, *args):
        self.n += 1
        return self.fn(x, *args)


def test_s1_scalar_output_issue_polynomial():
    def f(x):
        return x - 20.16 * x**3 + 256 * x**5

    d, e = jacobi(f, 0.0)
    assert_allclose(d, 1.0, rtol=1e-7)
    assert e < 1e-6


def test_s1_scalar_output_needs_degree_three():
    d, e = jacobi(cubic_bad, 0.0)
    assert_allclose(d, 1.0, rtol=1e-6)
    assert e < 1e-5


def test_s1_list_output_with_integer_x():
    def f(x):
        return [3 * x, central_bad(x), cubic_bad(x, scale=2.0)]

    d, e = jacobi(f, 0)
    assert_allclose(d, [3.0, 1.0, 2.0], rtol=1e-6)
    assert np.all(e < 1e-5)


def test_s1_two_dimensional_output():
    def f(x):
        return np.array(
            [
                [central_bad(x), 3 * x, cubic_bad(x)],
                [central_bad(x, scale=-2.0), x**2, cubic_bad(x, scale=0.5)],
            ]
        )

    d, e = jacobi(f, 0.0)
    assert d.shape == (2, 3)
    assert_allclose(d, [[1.0, 3.0, 1.0], [-2.0, 0.0, 0.5]], rtol=1e-6, atol=1e-9)
    assert np.all(e < 1e-5)


def test_s1_each_output_as_if_computed_alone():
    fns = [lambda x: 3 * x, central_bad, cubic_bad, np.exp]

    def f(x):
        return np.array([g(x) for g in fns])

    d, e = jacobi(f, 0.0)
    assert_allclose(d, [3.0, 1.0, 1.0, 1.0], rtol=1e-6)
    for i, g in enumerate(fns):
        di, _ = jacobi(g, 0.0)
        assert_allclose(d[i], di, rtol=1e-8)


def test_s1_state_not_carried_between_elements_of_x():
    def g1(x):
        return np.array([3.0 * x[0] + central_bad(x[1]), cubic_bad(x[1]) - 2.0 * x[0]])

    d, e = jacobi(g1, [1.0, 0.0])
    assert_allclose(d, [[3.0, 1.0], [-2.0, 1.0]], rtol=1e-6)

    def g2(x):
        return np.array([central_bad(x[0]) + 3.0 * x[1], cubic_bad(x[0]) - 2.0 * x[1]])

    d, e = jacobi(g2, [0.0, 1.0])
    assert_allclose(d, [[1.0, 3.0], [1.0, -2.0]], rtol=1e-6)


def test_s2_caller_maxgrad_two():
    d, e = jacobi(central_bad, 0.0, maxgrad=2)
    assert_allclose(d, 1.0, rtol=1e-7)
    assert e < 1e-6


def test_s2_caller_maxgrad_four_scalar():
    d, e = jacobi(quartic_bad, 0.0, maxgrad=4)
    assert_allclose(d, 1.0, rtol=1e-6)
    assert e < 1e-5


def test_s2_caller_maxgrad_four_next_to_other_outputs():
    def f(x):
        return np.array([3 * x, quartic_bad(x, scale=-2.0), central_bad(x)])

    d, e = jacobi(f, 0.0, maxgrad=4)
    assert_allclose(d, [3.0, -2.0, 1.0], rtol=1e-6)
    assert np.all(e < 1e-5)


def test_s3_nonzero_x_default_step():
    d, e = jacobi(lambda x: central_bad(x, 2.0, 0.5), 2.0)
    assert_allclose(d, 1.0, rtol=1e-7)


def test_s3_explicit_central():
    d, e = jacobi(central_bad, 0.0, method=0)
    assert_allclose(d, 1.0, rtol=1e-7)


def test_s3_array_x_jacobian():
    def f(x):
        return np.array(
            [central_bad(x[0]) + 3.0 * x[1], central_bad(x[1], 2.0, 0.5, scale=4.0)]
        )

    d, e = jacobi(f, np.array([0.0, 2.0]))
    assert_allclose(d, [[1.0, 3.0], [0.0, 4.0]], rtol=1e-6, atol=1e-8)


def test_s3_mask():
    def f(x):
        return np.array(
            [
                central_bad(x[0]),
                central_bad(x[1], 2.0, 0.5),
                central_bad(x[2], 4.0, 1.0, scale=-3.0),
            ]
        )

    d, e = jacobi(f, [0.0, 2.0, 4.0], mask=np.array([True, False, True]))
    assert np.all(d[:, 1] == 0)
    assert_allclose(d, np.diag([1.0, 0.0, -3.0]), rtol=1e-6, atol=1e-8)


def test_s3_diagonal():
    x = np.array([1.0, 2.0, 3.0])
    scales = np.array([1.0, 5.0, -2.0])

    def f(z):
        return central_bad(z, x, 0.25, scales)

    d, e = jacobi(f, x, diagonal=True)
    assert_allclose(d, scales, rtol=1e-6)


def test_s3_diagonal_mask_backward():
    x = np.array([1.0, 2.0, 3.0])
    scales = np.array([1.0, 2.0, 3.0])

    def f(z):
        return forward_bad(z, x, 0.25, scales)

    d, e = jacobi(f, x, diagonal=True, method=-1, mask=np.array([True, True, False]))
    assert_allclose(d, [1.0, 2.0, 0.0], rtol=1e-6, atol=1e-8)


def test_s3_diagonal_auto_forward():
    x = np.array([1.0, 2.0, 3.0])
    scales = np.array([1.0, 2.0, 3.0])

    def f(z):
        return np.where(z - x >= 0, forward_bad(z, x, 0.25, scales), np.nan)

    d, e = jacobi(f, x, diagonal=True)
    assert_allclose(d, scales, rtol=1e-6)


@pytest.mark.parametrize('method', [1, -1])
def test_s3_explicit_one_sided(method):
    def f(x):
        return np.array([forward_bad(x), 2.0 * x])

    d, e = jacobi(f, 0.0, method=method)
    assert_allclose(d, [1.0, 2.0], rtol=1e-6)


@pytest.mark.parametrize('direction', [1, -1])
def test_s3_auto_detected_one_sided(direction):
    def f(x):
        return np.where(direction * x >= 0, forward_bad(x), np.nan)

    d, e = jacobi(f, 0.0)
    assert_allclose(d, 1.0, rtol=1e-6)


def test_s3_auto_detect_per_element_of_x():
    def f(x):
        return np.array(
            [np.where(x[0] >= 0, forward_bad(x[0]), np.nan), central_bad(x[1], 4.0, 1.0)]
        )

    d, e = jacobi(f, [0.0, 4.0])
    assert_allclose(d, [[1.0, 0.0], [0.0, 1.0]], rtol=1e-6, atol=1e-8)


def test_s3_custom_step_central():
    d, e = jacobi(lambda x: central_bad(x, 4.0, 0.5), 4.0, step=(0.125, 0.5))
    assert_allclose(d, 1.0, rtol=1e-7)


def test_s3_custom_step_forward_explicit():
    d, e = jacobi(
        lambda x: forward_bad_half(x, 4.0, 0.5), 4.0, method=1, step=(0.125, 0.5)
    )
    assert_allclose(d, 1.0, rtol=1e-6)


def test_s3_custom_step_backward_auto():
    def f(x):
        return np.where(x <= 4.0, forward_bad_half(x, 4.0, 0.5), np.nan)

    d, e = jacobi(f, 4.0, step=(0.125, 0.5))
    assert_allclose(d, 1.0, rtol=1e-6)


def test_s3_magnitudes_central():
    scales = np.array([1e12, 1e-14, -7.0])

    def f(x):
        return np.array([central_bad(x, scale=s) for s in scales])

    d, e = jacobi(f, 0.0)
    assert_allclose(d, scales, rtol=1e-6)
    assert np.all(e < 1e-6 * np.abs(scales))


def test_s3_magnitudes_forward():
    scales = np.array([1e12, 1e-14, -7.0])

    def f(x):
        return np.array([forward_bad(x, scale=s) for s in scales])

    d, e = jacobi(f, 0.0, method=1)
    assert_allclose(d, scales, rtol=1e-6)


def test_s4_maxiter_runs_out_keeps_smallest_error_pair():
    d, e = jacobi(central_bad, 0.0, maxiter=3)
    assert_allclose(d, 0.74375, rtol=1e-9)
    assert e < 0.004


def test_s4_maxiter_runs_out_mixed_outputs():
    def f(x):
        return np.array([cubic_bad(x), central_bad(x)])

    d, e = jacobi(f, 0.0, maxiter=4)
    expected0 = 0.5 * (cubic_d(1.0) + cubic_d(0.5))
    assert_allclose(d[0], expected0, rtol=1e-9)
    assert e[0] < 1e-3
    assert_allclose(d[1], 1.0, rtol=1e-7)
    assert e[1] < 1e-6


def test_s4_forward_maxiter_keeps_smallest_error_pair():
    d, e = jacobi(forward_bad, 0.0, method=1, maxiter=3)
    expected = 0.5 * (forward_d(1.0) + forward_d(0.125))
    assert_allclose(d, expected, rtol=1e-9)
    assert e < 0.01


def test_s5_rtol_finishes_output_while_other_continues():
    def f(x):
        return np.array([central_bad(x), np.exp(4.0 * x)])

    d, e = jacobi(f, 0.0, rtol=0.01)
    assert_allclose(d[0], 0.74375, rtol=1e-9)
    assert e[1] <= 0.01 * abs(d[1])
    assert abs(d[1] - 4.0) < 0.05


def test_s5_rtol_met_early_for_one_output_not_for_other():
    def f(x):
        return np.array([cubic_bad(x), central_bad(x)])

    d, e = jacobi(f, 0.0, rtol=1e-4)
    expected0 = 0.5 * (cubic_d(1.0) + cubic_d(0.5))
    assert_allclose(d[0], expected0, rtol=1e-9)
    assert_allclose(d[1], 1.0, rtol=1e-6)


def test_s5_rtol_not_met_carries_on():
    d, e = jacobi(central_bad, 0.0, rtol=1e-3)
    assert_allclose(d, 1.0, rtol=1e-6)


@pytest.mark.parametrize('m', [1, 2, 3])
def test_s5_maxiter_is_hard_limit(m):
    c = Counter(cubic_bad)
    d, e = jacobi(c, 0.0, maxiter=m)
    assert c.n <= 2 * m + 1
    if m == 1:
        expected = cubic_d(1.0)
    else:
        expected = 0.5 * (cubic_d(1.0) + cubic_d(0.5))
    assert_allclose(d, expected, rtol=1e-9)


def test_s6_linear_function_large_maxiter_few_calls():
    c = Counter(lambda x: 3.0 * x)
    d, e = jacobi(c, 0.0, maxiter=50)
    assert_allclose(d, 3.0, rtol=1e-12)
    assert c.n <= 30


def test_s6_issue_function_large_maxiter_bounded_calls():
    def g(x):
        return np.array([x - 20.16 * x**3 + 256 * x**5, 3 * x])

    c = Counter(g)
    d, e = jacobi(c, 0.0, maxiter=50)
    assert_allclose(d, [1.0, 3.0], rtol=1e-7)
    assert c.n <= 50


@pytest.mark.parametrize(
    'fn, x, expected',
    [
        (np.exp, 1.0, np.e),
        (lambda x: x**3 - 2.0 * x, 1.5, 3 * 1.5**2 - 2.0),
        (np.sin, 0.3, np.cos(0.3)),
    ],
)
def test_s6_accurate_functions_stay_accurate(fn, x, expected):
    d, e = jacobi(fn, x)
    assert_allclose(d, expected, rtol=1e-9)
    assert e < 1e-7


def test_s6_accurate_vector_jacobian_and_diagonal():
    def f(x):
        return np.array([x[0] * np.cos(x[1]), x[0] * np.sin(x[1])])

    x = np.array([2.0, 0.7])
    d, e = jacobi(f, x)
    expected = [[np.cos(0.7), -2.0 * np.sin(0.7)], [np.sin(0.7), 2.0 * np.cos(0.7)]]
    assert_allclose(d, expected, rtol=1e-9, atol=1e-12)
    xs = np.array([0.5, 1.0, 2.0])
    d, e = jacobi(np.sin, xs, diagonal=True)
    assert_allclose(d, np.cos(xs), rtol=1e-9, atol=1e-12)


def test_s6_accurate_auto_forward():
    def f(x):
        return np.where(x >= 1.0, np.log(x), np.nan)

    d, e = jacobi(f, 1.0)
    assert_allclose(d, 1.0, rtol=1e-7)
