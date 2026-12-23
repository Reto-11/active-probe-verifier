import numpy as np

from skbase.utils.deep_equals import deep_equals


def test_s1_large_object_array_difference_beyond_10000():
    x = np.array(list(range(10001)), dtype=object)
    y = x.copy()
    y[10000] = -1
    assert not deep_equals(x, y)

    x2 = np.array(list(range(20000)), dtype=object).reshape(100, 200)
    y2 = x2.copy()
    y2[99, 199] = -5
    assert not deep_equals(x2, y2)

    assert deep_equals(x, x.copy())
