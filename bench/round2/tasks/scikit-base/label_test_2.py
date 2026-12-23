import math

import numpy as np
import pytest

from skbase.utils.deep_equals import deep_equals


def oarr(values, shape=None):
    values = list(values)
    a = np.empty(len(values), dtype=object)
    for i, v in enumerate(values):
        a[i] = v
    if shape is not None:
        a = a.reshape(shape)
    return a


class Foo:
    def __init__(self, v):
        self.v = v


def foo_plugin(x, y, return_msg=False):
    if not isinstance(x, Foo):
        return None
    eq = x.v == y.v
    if return_msg:
        return eq, "" if eq else ".foo"
    return eq


# ---------------- S1 ----------------

@pytest.mark.parametrize("pos", [0, 1, 4, 9])
def test_s1_difference_at_any_position_1d(pos):
    x = oarr(range(10))
    vals = list(range(10))
    vals[pos] = 100
    y = oarr(vals)
    assert not deep_equals(x, y)
    assert not deep_equals(y, x)


def test_s1_large_array_last_difference():
    x = oarr(range(1000))
    vals = list(range(1000))
    vals[-1] = -1
    y = oarr(vals)
    assert not deep_equals(x, y)
    assert deep_equals(x, oarr(range(1000)))


def test_s1_2d_difference_last_element():
    x = oarr(range(6), (2, 3))
    y = oarr([0, 1, 2, 3, 4, 50], (2, 3))
    assert not deep_equals(x, y)
    assert deep_equals(x, oarr(range(6), (2, 3)))


def test_s1_3d_difference():
    x = oarr(range(24), (2, 3, 4))
    vals = list(range(24))
    vals[17] = "z"
    y = oarr(vals, (2, 3, 4))
    assert not deep_equals(x, y)
    assert deep_equals(x, oarr(range(24), (2, 3, 4)))


def test_s1_fortran_vs_c_layout_equal():
    x = oarr(range(6), (2, 3))
    y = np.asfortranarray(oarr(range(6), (2, 3)))
    assert deep_equals(x, y)
    assert deep_equals(y, x)


def test_s1_fortran_vs_c_layout_unequal():
    x = oarr(range(6), (2, 3))
    y = np.asfortranarray(oarr(range(6), (2, 3)))
    y[1, 2] = 99
    assert not deep_equals(x, y)


def test_s1_noncontiguous_view():
    base = oarr([1, 9, 2, 9, 3])
    x = base[::2]
    assert deep_equals(x, oarr([1, 2, 3]))
    assert not deep_equals(x, oarr([1, 2, 4]))


def test_s1_transposed_view():
    a = oarr(range(6), (2, 3))
    t = a.T
    expected = oarr([0, 3, 1, 4, 2, 5], (3, 2))
    assert deep_equals(t, expected)
    other = oarr([0, 3, 1, 4, 2, 6], (3, 2))
    assert not deep_equals(t, other)


def test_s1_repeated_calls_and_inputs_unchanged():
    x = oarr([1, "a", [1, 2]])
    y = oarr([1, "a", [1, 3]])
    for _ in range(3):
        assert not deep_equals(x, y)
        assert deep_equals(x, oarr([1, "a", [1, 2]]))
    assert x[2] == [1, 2] and y[2] == [1, 3]


# ---------------- S2 ----------------

def test_s2_int_vs_float_element():
    assert not deep_equals(oarr([1, 2, 3]), oarr([1, 2.0, 3]))


def test_s2_int_vs_bool_element_last():
    assert not deep_equals(oarr([0, 5, 1]), oarr([0, 5, True]))


def test_s2_nan_equal_nan():
    x = oarr([1, float("nan"), "b"])
    y = oarr([1, float("nan"), "b"])
    assert deep_equals(x, y)
    assert not deep_equals(x, oarr([1, float("nan"), "c"]))


def test_s2_nested_lists_and_dicts():
    x = oarr([[1, 2], {"a": [3]}, (4, 5)])
    y = oarr([[1, 2], {"a": [3]}, (4, 5)])
    assert deep_equals(x, y)
    assert not deep_equals(x, oarr([[1, 2], {"a": [4]}, (4, 5)]))
    assert not deep_equals(x, oarr([[1, 2], {"a": [3]}, (4, 6)]))
    assert not deep_equals(x, oarr([[1, 2.0], {"a": [3]}, (4, 5)]))


def test_s2_nested_arrays_as_elements():
    x = oarr([np.array([1.0, np.nan]), np.array([1, 2])])
    y = oarr([np.array([1.0, np.nan]), np.array([1, 2])])
    assert deep_equals(x, y)
    assert not deep_equals(x, oarr([np.array([1.0, np.nan]), np.array([1, 3])]))
    assert not deep_equals(x, oarr([np.array([1.0, np.nan]), np.array([1.0, 2.0])]))


def test_s2_plugins_apply_to_elements():
    x = oarr([1, Foo(1), Foo(2)])
    y = oarr([1, Foo(1), Foo(2)])
    assert deep_equals(x, y, plugins=[foo_plugin])
    z = oarr([1, Foo(1), Foo(3)])
    assert not deep_equals(x, z, plugins=[foo_plugin])
    res = deep_equals(x, y, return_msg=True, plugins=[foo_plugin])
    assert res[0] and res[1] == ""


def test_s2_plugins_apply_nested_in_elements():
    x = oarr([[Foo(1)], {"k": Foo(2)}])
    y = oarr([[Foo(1)], {"k": Foo(2)}])
    assert deep_equals(x, y, plugins=[foo_plugin])
    z = oarr([[Foo(1)], {"k": Foo(5)}])
    assert not deep_equals(x, z, plugins=[foo_plugin])


# ---------------- S3 ----------------

def test_s3_inside_list_and_tuple():
    x = oarr([1, 2, 3])
    y = oarr([1, 2, 4])
    assert not deep_equals([0, x], [0, y])
    assert not deep_equals((x,), (y,))
    assert deep_equals([0, x], [0, oarr([1, 2, 3])])
    assert deep_equals((x,), (oarr([1, 2, 3]),))


def test_s3_inside_dict():
    x = {"a": oarr([1, "q"]), "b": 1}
    assert not deep_equals(x, {"a": oarr([1, "r"]), "b": 1})
    assert deep_equals(x, {"a": oarr([1, "q"]), "b": 1})


def test_s3_inside_object_array():
    x = oarr([0, oarr([1, 2, 3])])
    y = oarr([0, oarr([1, 2, 4])])
    assert not deep_equals(x, y)
    assert deep_equals(x, oarr([0, oarr([1, 2, 3])]))


def test_s3_plugins_through_containers():
    x = {"a": [oarr([Foo(1), Foo(2)])]}
    y = {"a": [oarr([Foo(1), Foo(2)])]}
    z = {"a": [oarr([Foo(1), Foo(7)])]}
    assert deep_equals(x, y, plugins=[foo_plugin])
    assert not deep_equals(x, z, plugins=[foo_plugin])


# ---------------- S4 ----------------

def test_s4_issue_example_message():
    res = deep_equals(oarr([1, 2, 3]), oarr([1, 2, 4]), return_msg=True)
    assert not res[0]
    assert res[1].startswith("[2]")


def test_s4_equal_message_empty():
    res = deep_equals(oarr([1, "a", 3]), oarr([1, "a", 3]), return_msg=True)
    assert res[0]
    assert res[1] == ""


def test_s4_first_of_several_differences():
    res = deep_equals(oarr([0, 1, 2, 3]), oarr([0, 9, 2, 9]), return_msg=True)
    assert not res[0]
    assert res[1].startswith("[1]")


def test_s4_2d_row_major_index():
    x = oarr(range(6), (2, 3))
    y = oarr([0, 1, 2, 3, 40, 5], (2, 3))
    res = deep_equals(x, y, return_msg=True)
    assert not res[0]
    assert res[1].startswith("[4]")


def test_s4_fortran_layout_row_major_index():
    x = oarr(range(6), (2, 3))
    y = np.asfortranarray(oarr(range(6), (2, 3)))
    y[1, 0] = 99
    res = deep_equals(x, y, return_msg=True)
    assert not res[0]
    assert res[1].startswith("[3]")
    res2 = deep_equals(y, x, return_msg=True)
    assert not res2[0]
    assert res2[1].startswith("[3]")


def test_s4_3d_index_and_large_index():
    x = oarr(range(24), (2, 3, 4))
    vals = list(range(24))
    vals[13] = None
    res = deep_equals(x, oarr(vals, (2, 3, 4)), return_msg=True)
    assert not res[0]
    assert res[1].startswith("[13]")
    vals = list(range(1000))
    vals[999] = -5
    res = deep_equals(oarr(range(1000)), oarr(vals), return_msg=True)
    assert not res[0]
    assert res[1].startswith("[999]")


def test_s4_type_difference_index():
    res = deep_equals(oarr([1, 2, 3]), oarr([1, 2.0, 3]), return_msg=True)
    assert not res[0]
    assert res[1].startswith("[1]")


def test_s4_nested_element_index():
    x = oarr([[1], [2], {"a": 1}])
    y = oarr([[1], [2], {"a": 2}])
    res = deep_equals(x, y, return_msg=True)
    assert not res[0]
    assert res[1].startswith("[2]")


def test_s4_equal_with_nan_and_empty():
    res = deep_equals(oarr([float("nan")]), oarr([float("nan")]), return_msg=True)
    assert res[0] and res[1] == ""
    res = deep_equals(np.empty((0,), dtype=object), np.empty((0,), dtype=object), return_msg=True)
    assert res[0] and res[1] == ""


# ---------------- S5 ----------------

def test_s5_different_ndim_unequal():
    x = oarr([1, 2])
    y = oarr([1, 2], (1, 2))
    assert not deep_equals(x, y)
    assert not deep_equals(x, y, return_msg=True)[0]


def test_s5_different_shape_unequal():
    assert not deep_equals(oarr(range(6), (2, 3)), oarr(range(6), (3, 2)))
    assert not deep_equals(oarr([1, 2]), oarr([1, 2, 3]))


def test_s5_different_dtype_unequal():
    assert not deep_equals(np.array([1, 2, 3]), oarr([1, 2, 3]))
    assert not deep_equals(oarr([1, 2, 3]), np.array([1, 2, 3]))
    assert not deep_equals(np.array([1, 2]), np.array([1.0, 2.0]))


def test_s5_empty_object_arrays():
    assert deep_equals(np.empty((0,), dtype=object), np.empty((0,), dtype=object))
    assert deep_equals(np.empty((0, 3), dtype=object), np.empty((0, 3), dtype=object))
    assert not deep_equals(np.empty((0, 3), dtype=object), np.empty((0, 2), dtype=object))


def test_s5_zero_dim_object_arrays():
    a = np.empty((), dtype=object)
    a[()] = 5
    b = np.empty((), dtype=object)
    b[()] = 5
    c = np.empty((), dtype=object)
    c[()] = 6
    d = np.empty((), dtype=object)
    d[()] = 5.0
    assert deep_equals(a, b)
    assert not deep_equals(a, c)
    assert not deep_equals(a, d)
    e = np.empty((), dtype=object)
    e[()] = [1, 2]
    f = np.empty((), dtype=object)
    f[()] = [1, 2]
    g = np.empty((), dtype=object)
    g[()] = [1, 3]
    assert deep_equals(e, f)
    assert not deep_equals(e, g)


def test_s5_numeric_arrays_unchanged():
    assert deep_equals(np.array([1.0, np.nan, 3.0]), np.array([1.0, np.nan, 3.0]))
    assert not deep_equals(np.array([1.0, np.nan, 3.0]), np.array([1.0, np.nan, 4.0]))
    assert deep_equals(np.arange(12).reshape(3, 4), np.arange(12).reshape(3, 4))
    assert not deep_equals(np.arange(12).reshape(3, 4), np.arange(1, 13).reshape(3, 4))
    res = deep_equals(np.array([1, 2]), np.array([1, 2]), return_msg=True)
    assert res[0]


def test_s5_string_arrays_unchanged():
    assert deep_equals(np.array(["a", "b"]), np.array(["a", "b"]))
    assert not deep_equals(np.array(["a", "b"]), np.array(["a", "c"]))
