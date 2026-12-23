from numpy.testing import assert_allclose

from jacobi import jacobi


def test_s6_linear_function_forward_larger_maxgrad_still_accurate():
    def f(x):
        return 2.0 * x

    d, e = jacobi(f, 0.0, method=1, maxgrad=6)
    assert_allclose(d, 2.0, rtol=1e-7)
    assert e < 1e-6
