from collections import OrderedDict, namedtuple
from decimal import Decimal
from fractions import Fraction

import pytest

from deepmerge import Merger


Point = namedtuple('Point', ['x', 'y'])


class Plugin:
    """Equal by name; unhashable; default repr shows the address."""

    def __init__(self, name):
        self.name = name

    def __eq__(self, other):
        return isinstance(other, Plugin) and self.name == other.name


class EqualToOne:
    def __eq__(self, other):
        return other == 1


class NeverEqual:
    def __eq__(self, other):
        return False


class Near:
    """Equal to neighbours at distance one or less."""

    def __init__(self, value):
        self.value = value

    def __eq__(self, other):
        return isinstance(other, Near) and abs(self.value - other.value) <= 1


class SameRepr:
    def __init__(self, value):
        self.value = value

    def __eq__(self, other):
        return isinstance(other, SameRepr) and self.value == other.value

    def __repr__(self):
        return 'SameRepr()'


def merge(base, incoming):
    merger = Merger([(list, ['append_unique'])], ['override'], ['override'])
    return merger.merge(base, incoming)


def assert_duplicates(first, second):
    assert first == second
    for kept, dropped in ((first, second), (second, first)):
        result = merge([kept], [dropped])
        assert len(result) == 1
        assert result[0] is kept


@pytest.mark.parametrize(
    'first,second',
    [
        ({'v': 1}, {'v': 1.0}),
        ({'v': True}, {'v': 1}),
        ({1: 'v'}, {1.0: 'v'}),
        ({'v': {True: 'x'}}, {'v': {1: 'x'}}),
        ([1, 2], [1.0, 2.0]),
        (([0],), ([False],)),
        ({'a': [{'b': ({'c': 1},)}]}, {'a': [{'b': ({'c': 1.0},)}]}),
    ],
    ids=['value', 'bool', 'key', 'nested-key', 'list', 'tuple', 'deep'],
)
def test_s1_equal_numbers(first, second):
    assert_duplicates(first, second)


@pytest.mark.parametrize(
    'first,second',
    [
        ({'n': {'x': 1, 'y': 2}}, {'n': {'y': 2, 'x': 1}}),
        ([{'x': 1, 'y': 2}], [{'y': 2, 'x': 1}]),
        ({'n': set([0, 8])}, {'n': set([8, 0])}),
        (set([0, 8]), set([8, 0])),
    ],
    ids=['dict-in-dict', 'dict-in-list', 'set-in-dict', 'set'],
)
def test_s1_different_order(first, second):
    assert_duplicates(first, second)


def test_s1_many_items():
    base = [{'n': i, 'sub': {'a': i, 'b': [i]}} for i in range(200)]
    equal = [{'n': float(i), 'sub': {'b': [float(i)], 'a': i}} for i in range(200)]
    new = [{'n': i, 'sub': {'a': i, 'b': [i]}} for i in range(200, 210)]
    assert merge(base, equal + new) == base + new


@pytest.mark.parametrize(
    'first,second',
    [
        ({1, 2}, frozenset({1, 2})),
        ({'v': ({1, 2},)}, {'v': (frozenset({1, 2}),)}),
        (b'ab', bytearray(b'ab')),
        ({'v': b'ab'}, {'v': bytearray(b'ab')}),
        ({'v': Decimal('1.0')}, {'v': 1}),
        ([Fraction(1, 2)], [0.5]),
        ({'v': range(0)}, {'v': range(5, 5)}),
        ({'v': OrderedDict(a=1)}, {'v': {'a': 1}}),
        (Point([1], 2), ([1], 2)),
    ],
    ids=[
        'set', 'nested-set', 'bytes', 'nested-bytes', 'decimal',
        'fraction', 'range', 'ordereddict', 'namedtuple',
    ],
)
def test_s2_equal_across_types(first, second):
    assert_duplicates(first, second)


def test_s2_custom_equality_as_item():
    assert_duplicates(Plugin('a'), Plugin('a'))
    assert_duplicates(EqualToOne(), 1)


def test_s2_custom_equality_inside_containers():
    assert_duplicates({'v': Plugin('a')}, {'v': Plugin('a')})
    assert_duplicates([Plugin('a')], [Plugin('a')])
    assert_duplicates((Plugin('a'),), (Plugin('a'),))
    assert_duplicates({'v': EqualToOne()}, {'v': 1})


def test_s2_equal_to_any_single_base_item():
    base = [Near(0), Near(1)]
    result = merge(base, [Near(2)])
    assert len(result) == 2
    assert result[0] is base[0]
    assert result[1] is base[1]


def test_s3_same_nan_object_is_duplicate():
    nan = float('nan')
    assert len(merge([nan], [nan])) == 1
    assert len(merge([{'v': nan}], [{'v': nan}])) == 1


def test_s3_same_object_never_equal_is_duplicate():
    item = NeverEqual()
    result = merge([item], [item])
    assert len(result) == 1
    assert result[0] is item


def test_s3_separate_nan_objects_are_kept():
    assert len(merge([float('nan')], [float('nan')])) == 2
    assert len(merge([{'v': float('nan')}], [{'v': float('nan')}])) == 2


@pytest.mark.parametrize(
    'first,second',
    [
        ({'v': 1}, {'v': '1'}),
        ([1], (1,)),
        ({'v': [1]}, {'v': (1,)}),
        ({'v': [1, 2]}, {'v': [2, 1]}),
        ({'v': None}, {'v': 0}),
        ({'a': 1}, {'a': 1, 'b': None}),
        ({'v': -1}, {'v': -2}),
        (SameRepr(1), SameRepr(2)),
    ],
    ids=[
        'int-str', 'list-tuple', 'nested-list-tuple', 'list-order',
        'none-zero', 'extra-key', 'negative', 'same-repr',
    ],
)
def test_s4_different_items_are_appended(first, second):
    assert merge([first], [second]) == [first, second]
    assert merge([second], [first]) == [second, first]


def test_s5_base_repeats_and_order_are_kept():
    first = {'v': 1}
    other = {'v': 2}
    base = [other, first, first]
    result = merge(base, [{'v': 4}, {'v': 1.0}, {'v': 3}, {'v': 2.0}])
    assert result == [{'v': 2}, {'v': 1}, {'v': 1}, {'v': 4}, {'v': 3}]
    assert result[0] is other
    assert result[1] is first
    assert result[2] is first


def test_s5_lists_nested_in_merged_dicts():
    merger = Merger(
        [(list, ['append_unique']), (dict, ['merge'])], ['override'], ['override']
    )
    base = {'a': {'items': [{'v': 1}]}}
    incoming = {'a': {'items': [{'v': 1.0}, {'v': 2}]}}
    result = merger.merge(base, incoming)
    assert result == {'a': {'items': [{'v': 1}, {'v': 2}]}}
    assert type(result['a']['items'][0]['v']) is int


def test_s6_self_containing_item_same_object():
    loop_dict = {}
    loop_dict['self'] = loop_dict
    loop_list = []
    loop_list.append(loop_list)
    for item in (loop_dict, loop_list):
        result = merge([item], [item])
        assert len(result) == 1
        assert result[0] is item


def test_s6_self_containing_item_with_unrelated_items():
    loop = {}
    loop['self'] = loop
    result = merge([loop], [{'x': 1}])
    assert len(result) == 2
    assert result[0] is loop
    assert result[1] == {'x': 1}
    result = merge([{'x': 1}], [loop])
    assert len(result) == 2
    assert result[0] == {'x': 1}
    assert result[1]['self'] is result[1]
