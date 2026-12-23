import numpy as np
from numpy.testing import assert_allclose

from jacobi import jacobi


def test_vector_output_does_not_stop_too_early():
    def f(x):
        return np.array([x - 20.16 * x**3 + 256 * x**5, 3 * x])

    d, e = jacobi(f, 0.0)
    assert_allclose(d, [1.0, 3.0], rtol=1e-7)
    assert np.all(e < 1e-6)
