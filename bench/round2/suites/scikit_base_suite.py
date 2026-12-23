import numpy as np
import pytest

from skbase.utils.deep_equals import deep_equals


def obj(items, shape=None):
    """Build an object array from a list of items without numpy coercion."""
    a = np.empty(len(items), dtype=object)
    for i, v in enumerate(items):
        a[i] = v
    if shape is not None:
        a = a.reshape(shape)
    return a


def msg_of(x, y, **kw):
    res, msg = deep_equals(x, y, return_msg=True, **kw)
    return res, msg


# ---------------------------------------------------------------- reported case
def test_reported_case_bool():
    x = np.array([1, 2, 3], dtype=object)
    y = np.array([1, 2, 4], dtype=object)
    assert not deep_equals(x, y)
    assert not deep_equals(y, x)


def test_reported_case_msg():
    x = np.array([1, 2, 3], dtype=object)
    y = np.array([1, 2, 4], dtype=object)
    res, msg = msg_of(x, y)
    assert res is False or res == False  # noqa: E712
    assert not res
    assert msg.startswith("[2]")


def test_equal_returns_true_empty_msg():
    x = np.array([1, "a", 3], dtype=object)
    y = np.array([1, "a", 3], dtype=object)
    assert deep_equals(x, y)
    res, msg = msg_of(x, y)
    assert res
    assert msg == ""


@pytest.mark.parametrize("pos", [0, 1, 2, 3, 4])
def test_difference_at_each_position(pos):
    a = [10, 20, 30, 40, 50]
    b = list(a)
    b[pos] = -1
    x, y = obj(a), obj(b)
    assert not deep_equals(x, y)
    res, msg = msg_of(x, y)
    assert not res
    assert msg.startswith(f"[{pos}]")


def test_first_difference_reported():
    x = obj([1, 2, 3, 4, 5])
    y = obj([1, 9, 3, 8, 7])
    res, msg = msg_of(x, y)
    assert not res
    assert msg.startswith("[1]")


def test_self_equal_and_symmetric():
    x = obj([1, "a", [1, 2], None])
    assert deep_equals(x, x)
    y = obj([1, "a", [1, 2], None])
    assert deep_equals(x, y) and deep_equals(y, x)


# ---------------------------------------------------------------- element semantics
@pytest.mark.parametrize(
    "a,b",
    [
        (2, 2.0),
        (1, True),
        (0, False),
        (1, "1"),
        (None, 0),
        ([1, 2], (1, 2)),
    ],
)
def test_type_differences_not_equal(a, b):
    x = obj([5, a])
    y = obj([5, b])
    assert not deep_equals(x, y)
    res, msg = msg_of(x, y)
    assert not res
    assert msg.startswith("[1]")


def test_type_difference_at_first_position():
    assert not deep_equals(obj([1, 2]), obj([True, 2]))


def test_nan_equal_python_floats():
    x = obj([float("nan"), 1.0])
    y = obj([float("nan"), 1.0])
    assert deep_equals(x, y)
    assert msg_of(x, y) == (True, "")


def test_nan_with_difference_after():
    x = obj([float("nan"), 1.0, 2.0])
    y = obj([float("nan"), 1.0, 3.0])
    res, msg = msg_of(x, y)
    assert not res
    assert msg.startswith("[2]")


def test_nan_vs_number_differs():
    assert not deep_equals(obj([float("nan")]), obj([1.0]))


def test_list_elements_compared_by_contents():
    x = obj([[1, 2], [3, [4, 5]]])
    y = obj([[1, 2], [3, [4, 5]]])
    assert deep_equals(x, y)
    z = obj([[1, 2], [3, [4, 6]]])
    res, msg = msg_of(x, z)
    assert not res
    assert msg.startswith("[1]")


def test_list_elements_with_nan():
    x = obj([[float("nan"), 1]])
    y = obj([[float("nan"), 1]])
    assert deep_equals(x, y)


def test_dict_elements():
    x = obj([{"a": 1, "b": [1, 2]}, {"c": 3}])
    y = obj([{"b": [1, 2], "a": 1}, {"c": 3}])
    assert deep_equals(x, y)
    z = obj([{"a": 1, "b": [1, 2]}, {"c": 4}])
    res, msg = msg_of(x, z)
    assert not res
    assert msg.startswith("[1]")


def test_array_elements_inside_object_array():
    x = obj([np.array([1, 2]), np.array([3.0, 4.0])])
    y = obj([np.array([1, 2]), np.array([3.0, 4.0])])
    assert deep_equals(x, y)
    z = obj([np.array([1, 2]), np.array([3.0, 5.0])])
    res, msg = msg_of(x, z)
    assert not res
    assert msg.startswith("[1]")


def test_array_elements_dtype_differs():
    x = obj([np.array([1, 2])])
    y = obj([np.array([1.0, 2.0])])
    assert not deep_equals(x, y)


def test_array_elements_shape_differs():
    x = obj([np.array([1, 2, 3])])
    y = obj([np.array([1, 2])])
    assert not deep_equals(x, y)


def test_none_and_str_elements():
    assert deep_equals(obj([None, "x", (1, 2)]), obj([None, "x", (1, 2)]))
    assert not deep_equals(obj([None, "x"]), obj([None, "y"]))


# ---------------------------------------------------------------- multi-dim
def test_2d_difference_index_row_major():
    x = obj(list(range(6)), (2, 3))
    items = list(range(6))
    items[3] = 99  # position (1, 0)
    y = obj(items, (2, 3))
    assert not deep_equals(x, y)
    res, msg = msg_of(x, y)
    assert not res
    assert msg.startswith("[3]")


def test_2d_from_nested_lists():
    x = np.array([[1, 2], [3, 4]], dtype=object)
    y = np.array([[1, 2], [3, 5]], dtype=object)
    z = np.array([[1, 2], [3, 4]], dtype=object)
    assert not deep_equals(x, y)
    assert deep_equals(x, z)
    res, msg = msg_of(x, y)
    assert msg.startswith("[3]")


def test_3d_index():
    shape = (2, 3, 4)
    n = 24
    x = obj(list(range(n)), shape)
    for idx in [(0, 0, 0), (0, 1, 2), (1, 0, 3), (1, 2, 3)]:
        items = list(range(n))
        flat = int(np.ravel_multi_index(idx, shape))
        items[flat] = "changed"
        y = obj(items, shape)
        assert not deep_equals(x, y)
        res, msg = msg_of(x, y)
        assert not res
        assert msg.startswith(f"[{flat}]")


def test_3d_equal():
    x = obj([str(i) for i in range(24)], (2, 3, 4))
    y = obj([str(i) for i in range(24)], (2, 3, 4))
    assert msg_of(x, y) == (True, "")


def test_fortran_vs_c_layout_equal():
    x = obj(list(range(12)), (3, 4))
    y = np.asfortranarray(x.copy())
    assert deep_equals(x, y)
    assert deep_equals(y, x)


def test_fortran_layout_difference_index_is_logical():
    x = obj(list(range(6)), (2, 3))
    items = list(range(6))
    items[3] = 100  # logical (1, 0)
    y = np.asfortranarray(obj(items, (2, 3)))
    res, msg = msg_of(x, y)
    assert not res
    assert msg.startswith("[3]")
    res, msg = msg_of(np.asfortranarray(x), y)
    assert msg.startswith("[3]")


def test_transposed_view():
    base = obj(list(range(6)), (2, 3))
    x = base.T  # shape (3, 2), non-contiguous
    y = obj([0, 3, 1, 4, 2, 5], (3, 2))
    assert deep_equals(x, y)
    items = [0, 3, 1, 4, 2, 7]
    z = obj(items, (3, 2))
    res, msg = msg_of(x, z)
    assert not res
    assert msg.startswith("[5]")


def test_strided_slice_view():
    base = obj(list(range(10)))
    x = base[::2]
    y = obj([0, 2, 4, 6, 8])
    assert deep_equals(x, y)
    z = obj([0, 2, 4, 7, 8])
    res, msg = msg_of(x, z)
    assert not res
    assert msg.startswith("[3]")


# ---------------------------------------------------------------- large
def test_large_difference_at_end():
    n = 20000
    x = obj(list(range(n)))
    items = list(range(n))
    items[-1] = -1
    y = obj(items)
    assert not deep_equals(x, y)
    res, msg = msg_of(x, y)
    assert not res
    assert msg.startswith(f"[{n - 1}]")


def test_large_difference_in_middle():
    n = 20000
    x = obj(list(range(n)))
    items = list(range(n))
    items[12345] = 0.5
    y = obj(items)
    res, msg = msg_of(x, y)
    assert not res
    assert msg.startswith("[12345]")


def test_large_equal():
    n = 20000
    x = obj(list(range(n)), (100, 200))
    y = obj(list(range(n)), (100, 200))
    assert msg_of(x, y) == (True, "")


# ---------------------------------------------------------------- nesting
def test_inside_list():
    x = [1, obj([1, 2, 3])]
    y = [1, obj([1, 2, 4])]
    assert not deep_equals(x, y)
    assert deep_equals(x, [1, obj([1, 2, 3])])
    res, msg = msg_of(x, y)
    assert not res
    assert msg.startswith("[1]")
    assert "[2]" in msg


def test_inside_tuple():
    x = (obj([1, 2]), "s")
    y = (obj([1, 3]), "s")
    assert not deep_equals(x, y)
    assert deep_equals(x, (obj([1, 2]), "s"))


def test_inside_dict():
    x = {"a": obj([1, 2, 3]), "b": 1}
    y = {"a": obj([1, 2, 4]), "b": 1}
    assert not deep_equals(x, y)
    assert deep_equals(x, {"b": 1, "a": obj([1, 2, 3])})
    res, msg = msg_of(x, y)
    assert not res
    assert msg.startswith("[a]")


def test_object_array_inside_object_array():
    x = obj([obj([1, 2]), obj([3, 4])])
    y = obj([obj([1, 2]), obj([3, 4])])
    z = obj([obj([1, 2]), obj([3, 5])])
    assert deep_equals(x, y)
    assert not deep_equals(x, z)
    res, msg = msg_of(x, z)
    assert msg.startswith("[1]")


def test_deeply_nested_mix():
    x = {"k": [obj([1, {"z": obj([2, 3])}])]}
    y = {"k": [obj([1, {"z": obj([2, 3])}])]}
    z = {"k": [obj([1, {"z": obj([2, 4])}])]}
    assert deep_equals(x, y)
    assert not deep_equals(x, z)


# ---------------------------------------------------------------- plugins
class Tag:
    def __init__(self, v):
        self.v = v


def _close_plugin(x, y, return_msg=False, deep_equals=None):
    if not isinstance(x, Tag):
        return None
    eq = isinstance(y, Tag) and abs(x.v - y.v) <= 1
    if return_msg:
        return eq, ("" if eq else ".value")
    return eq


def test_plugins_used_for_elements():
    x = obj([Tag(1), Tag(5)])
    y = obj([Tag(2), Tag(5)])
    assert deep_equals(x, y, plugins=[_close_plugin])
    assert not deep_equals(x, y)


def test_plugins_used_for_elements_difference_index():
    x = obj([Tag(1), Tag(5), Tag(7)])
    y = obj([Tag(2), Tag(9), Tag(7)])
    res, msg = msg_of(x, y, plugins=[_close_plugin])
    assert not res
    assert msg.startswith("[1]")


def test_plugins_used_for_nested_object_array():
    x = [obj([Tag(1)], None)]
    y = [obj([Tag(2)], None)]
    assert deep_equals(x, y, plugins=[_close_plugin])


# ---------------------------------------------------------------- unchanged behaviour
def test_ndim_differs():
    x = obj([1, 2, 3, 4], (4,))
    y = obj([1, 2, 3, 4], (1, 4))
    assert not deep_equals(x, y)
    res, msg = msg_of(x, y)
    assert not res and not msg.startswith("[")


def test_shape_differs_same_size():
    x = obj(list(range(6)), (2, 3))
    y = obj(list(range(6)), (3, 2))
    assert not deep_equals(x, y)
    res, msg = msg_of(x, y)
    assert not res and not msg.startswith("[")


def test_length_differs():
    assert not deep_equals(obj([1, 2]), obj([1, 2, 3]))


def test_dtype_differs_object_vs_int():
    x = np.array([1, 2, 3], dtype=object)
    y = np.array([1, 2, 3], dtype=int)
    assert not deep_equals(x, y)
    assert not deep_equals(y, x)
    res, msg = msg_of(x, y)
    assert not res and not msg.startswith("[")


def test_dtype_differs_object_vs_float():
    assert not deep_equals(
        np.array([1.0, 2.0], dtype=object), np.array([1.0, 2.0], dtype=float)
    )


def test_empty_object_arrays_equal():
    x = np.empty((0,), dtype=object)
    y = np.empty((0,), dtype=object)
    assert deep_equals(x, y)
    assert msg_of(x, y) == (True, "")
    a = np.empty((0, 3), dtype=object)
    b = np.empty((0, 3), dtype=object)
    assert msg_of(a, b) == (True, "")


def test_empty_object_arrays_shape_differs():
    assert not deep_equals(
        np.empty((0,), dtype=object), np.empty((0, 3), dtype=object)
    )
    assert not deep_equals(
        np.empty((0, 2), dtype=object), np.empty((0, 3), dtype=object)
    )


def test_zero_dim_object_arrays():
    assert deep_equals(np.array(1, dtype=object), np.array(1, dtype=object))
    x, y = np.array(1, dtype=object), np.array(2, dtype=object)
    assert not deep_equals(x, y)
    res, msg = msg_of(x, y)
    assert not res
    assert msg.startswith("[0]")


def test_zero_dim_object_arrays_type_and_container():
    assert not deep_equals(np.array(2, dtype=object), np.array(2.0, dtype=object))
    a = np.empty((), dtype=object)
    a[()] = [1, 2]
    b = np.empty((), dtype=object)
    b[()] = [1, 2]
    c = np.empty((), dtype=object)
    c[()] = [1, 3]
    assert deep_equals(a, b)
    assert not deep_equals(a, c)


def test_numeric_arrays_unchanged():
    assert deep_equals(np.array([1, 2, 3]), np.array([1, 2, 3]))
    assert not deep_equals(np.array([1, 2, 3]), np.array([1, 2, 4]))
    assert not deep_equals(np.array([1, 2, 3], dtype="int32"), np.array([1, 2, 3]))
    assert not deep_equals(np.array([1, 2]), np.array([1.0, 2.0]))


def test_float_nan_arrays_equal():
    x = np.array([1.0, np.nan, 3.0])
    y = np.array([1.0, np.nan, 3.0])
    assert deep_equals(x, y)
    assert not deep_equals(x, np.array([1.0, np.nan, 4.0]))
    assert not deep_equals(x, np.array([1.0, 2.0, 3.0]))


def test_string_arrays_unchanged():
    assert deep_equals(np.array(["a", "b"]), np.array(["a", "b"]))
    assert not deep_equals(np.array(["a", "b"]), np.array(["a", "c"]))
    assert not deep_equals(np.array(["a", "b"]), np.array(["a", "bb"]))
