import numpy as np

from skbase.utils.deep_equals import deep_equals


def test_object_array_later_difference():
    x = np.array([1, 2, 3], dtype=object)
    y = np.array([1, 2, 4], dtype=object)
    assert not deep_equals(x, y)


def test_object_array_equal():
    x = np.array([1, 'a', 3], dtype=object)
    y = np.array([1, 'a', 3], dtype=object)
    assert deep_equals(x, y)
