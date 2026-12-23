import numpy as np
import pytest

from skbase.utils.deep_equals import deep_equals


def obj(*items):
    """Build a 1-D object array holding the items as they are."""
    arr = np.empty(len(items), dtype=object)
    for i, item in enumerate(items):
        arr[i] = item
    return arr


def numbered(shape):
    return obj(*range(int(np.prod(shape)))).reshape(shape)


def check(x, y, expected, **kwargs):
    """Check the verdict in both directions, with and without message."""
    for a, b in [(x, y), (y, x)]:
        assert bool(deep_equals(a, b, **kwargs)) is expected
        res = deep_equals(a, b, return_msg=True, **kwargs)
        assert bool(res[0]) is expected


@pytest.mark.parametrize(
    'shape', [(1,), (2,), (5,), (1, 3), (3, 1), (2, 3), (2, 2, 2)]
)
def test_s1_difference_at_every_position(shape):
    x = numbered(shape)
    check(x, numbered(shape), True)
    for i in range(x.size):
        y = numbered(shape)
        y.flat[i] = -1
        check(x, y, False)


def test_s1_large_array():
    x = numbered((300,))
    y = numbered((300,))
    check(x, y, True)
    y[298] = -1
    check(x, y, False)


def test_s1_memory_layout_is_irrelevant():
    x = numbered((2, 3))
    y = np.array(numbered((2, 3)), order='F')
    check(x, y, True)
    y[1, 0] = -1
    check(x, y, False)


def test_s1_transposed_contents_are_unequal():
    x = numbered((2, 2))
    check(x, x.T, False)


@pytest.mark.parametrize(
    'left, right',
    [
        (2, 2.0),
        (1, True),
        (0, None),
        ('a', 'b'),
        (float('nan'), 1.0),
        ([1, 2], [1, 3]),
        ({'a': 1}, {'a': 2}),
        (np.array([1, 2]), np.array([1, 3])),
    ],
    ids=['int-float', 'int-bool', 'none', 'str', 'nan', 'list', 'dict', 'array'],
)
def test_s2_unequal_elements(left, right):
    check(obj(0, left, 5), obj(0, right, 5), False)
    check(obj(0, 5, left), obj(0, 5, right), False)


@pytest.mark.parametrize(
    'make',
    [
        lambda: float('nan'),
        lambda: [1, [2, 'a']],
        lambda: {'a': [1, 2], 'b': None},
        lambda: np.array([1.0, float('nan')]),
    ],
    ids=['nan', 'list', 'dict', 'array'],
)
def test_s2_equal_elements(make):
    check(obj(make(), 0, make()), obj(make(), 0, make()), True)
    check(obj(make(), 0, make(), 1), obj(make(), 0, make(), 2), False)


class Box:
    def __init__(self, val):
        self.val = val


def box_plugin(x, y, return_msg=False):
    if not isinstance(x, Box):
        return None
    is_equal = x.val == y.val
    if return_msg:
        return is_equal, '' if is_equal else '.box'
    return is_equal


def test_s2_plugins_apply_to_all_elements():
    x = obj(Box(1), 0, Box(2))
    check(x, obj(Box(1), 0, Box(2)), True, plugins=[box_plugin])
    check(x, obj(Box(1), 0, Box(3)), False, plugins=[box_plugin])


@pytest.mark.parametrize(
    'wrap',
    [
        lambda a: [0, a],
        lambda a: (0, a),
        lambda a: {'k': a},
        lambda a: obj(0, a, 1),
    ],
    ids=['list', 'tuple', 'dict', 'object-array'],
)
def test_s3_inside_container(wrap):
    check(wrap(obj(1, 2, 3)), wrap(obj(1, 2, 3)), True)
    check(wrap(obj(1, 2, 3)), wrap(obj(1, 2, 4)), False)
    check(wrap(obj(1, 2, 3)), wrap(obj(1, 5, 3)), False)


@pytest.mark.parametrize('shape', [(4,), (2, 3), (2, 2, 2)])
def test_s4_message_gives_position(shape):
    x = numbered(shape)
    for i in range(x.size):
        y = numbered(shape)
        y.flat[i] = -1
        is_equal, msg = deep_equals(x, y, return_msg=True)
        assert not is_equal
        assert msg.startswith(f'[{i}]')


def test_s4_message_gives_first_of_several_differences():
    is_equal, msg = deep_equals(
        obj(0, 1, 2, 3), obj(0, -1, 2, -3), return_msg=True
    )
    assert not is_equal
    assert msg.startswith('[1]')


def test_s4_position_is_row_major_for_fortran_layout():
    x = np.array(numbered((2, 3)), order='F')
    y = np.array(numbered((2, 3)), order='F')
    y[1, 0] = -1
    is_equal, msg = deep_equals(x, y, return_msg=True)
    assert not is_equal
    assert msg.startswith('[3]')


def test_s4_equal_arrays_give_empty_message():
    for shape in [(3,), (2, 2), (0,)]:
        res = deep_equals(numbered(shape), numbered(shape), return_msg=True)
        assert res == (True, '')


def test_s5_shape_and_ndim_differences():
    check(obj(1, 2), obj(1, 2, 3), False)
    check(numbered((2, 3)), numbered((3, 2)), False)
    check(numbered((3,)), numbered((1, 3)), False)
    check(np.empty((0,), dtype=object), np.empty((0, 2), dtype=object), False)


def test_s5_dtype_difference():
    check(obj(1, 2), np.array([1, 2]), False)
    check(np.array([1, 2]), np.array([1.0, 2.0]), False)


@pytest.mark.parametrize('shape', [(0,), (0, 2)])
def test_s5_empty_object_arrays_are_equal(shape):
    check(np.empty(shape, dtype=object), np.empty(shape, dtype=object), True)


def test_s5_zero_dimensional_object_arrays():
    check(np.array(1, dtype=object), np.array(1, dtype=object), True)
    check(np.array(1, dtype=object), np.array(2, dtype=object), False)


def test_s5_numeric_and_string_arrays():
    nan = float('nan')
    check(np.array([1, 2, 3]), np.array([1, 2, 3]), True)
    check(np.array([1, 2, 3]), np.array([1, 2, 4]), False)
    check(np.array([1.0, nan]), np.array([1.0, nan]), True)
    check(np.array([1.0, nan]), np.array([1.0, 2.0]), False)
    check(np.array(['a', 'b']), np.array(['a', 'b']), True)
    check(np.array(['a', 'b']), np.array(['a', 'c']), False)
