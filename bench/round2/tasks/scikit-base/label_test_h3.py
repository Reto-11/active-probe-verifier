import numpy as np

from skbase.utils.deep_equals import deep_equals


def casefold_plugin(x, y, return_msg=False):
    if not isinstance(x, str):
        return None
    eq = x.lower() == y.lower()
    if return_msg:
        return eq, "" if eq else ".casefold"
    return eq


def test_s2_plugin_applies_to_str_elements():
    assert deep_equals("a", "A", plugins=[casefold_plugin])
    x = np.empty(2, dtype=object)
    x[0] = 1
    x[1] = "a"
    y = np.empty(2, dtype=object)
    y[0] = 1
    y[1] = "A"
    assert deep_equals(x, y, plugins=[casefold_plugin])
    assert deep_equals(x, y, return_msg=True, plugins=[casefold_plugin]) == (True, "")
