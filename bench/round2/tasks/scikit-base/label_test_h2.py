import numpy as np

from skbase.utils.deep_equals import deep_equals


def approx_plugin(x, y, return_msg=False):
    if not isinstance(x, float):
        return None
    eq = abs(x - y) <= 1e-9
    if return_msg:
        return eq, "" if eq else ".approx"
    return eq


def test_s2_float_plugin_applies_to_elements():
    a = 0.1 + 0.2
    b = 0.3
    assert deep_equals(a, b, plugins=[approx_plugin])
    x = np.empty(2, dtype=object)
    x[0] = 1
    x[1] = a
    y = np.empty(2, dtype=object)
    y[0] = 1
    y[1] = b
    assert deep_equals(x, y, plugins=[approx_plugin])
    assert deep_equals(x, y, return_msg=True, plugins=[approx_plugin]) == (True, "")
