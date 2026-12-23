import numpy as np

from jacobi import jacobi


def test_s6_stops_at_first_non_improvement_after_maxgrad():
    maxgrad = 3
    errs = {
        n: jacobi(np.exp, 1.0, maxgrad=maxgrad, maxiter=n)[1] for n in range(2, 40)
    }
    # iteration i is the last one run with maxiter = i + 1; it did not improve
    # the error estimate if the returned error is the same as with maxiter = i
    stop = next(i for i in range(maxgrad + 1, 39) if errs[i + 1] == errs[i])

    calls = []

    def f(x):
        calls.append(1)
        return np.exp(x)

    jacobi(f, 1.0, maxgrad=maxgrad, maxiter=50)
    n_large = len(calls)
    calls.clear()
    jacobi(f, 1.0, maxgrad=maxgrad, maxiter=stop + 1)
    assert n_large == len(calls)
