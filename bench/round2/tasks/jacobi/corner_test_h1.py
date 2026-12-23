import numpy as np
from numpy.testing import assert_allclose

from jacobi import jacobi


def tricky(t, d, g=3, h0=0.25, r=0.25, delta=1e-7):
    a = (delta - (1 - r**g)) / (1 - r)
    u = (t / h0) ** 2
    return t * (d + a * u + u**g)


def test_s1_larger_derivative_not_given_up_before_maxgrad():
    d, e = jacobi(lambda x: np.array([2 * x, tricky(x, 10.0)]), 0.0)
    assert_allclose(d, [2.0, 10.0], atol=1e-6)
