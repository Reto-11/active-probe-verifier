import math
from collections import Counter, OrderedDict, defaultdict, namedtuple
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from fractions import Fraction

from deepmerge import Merger


def lm():
    return Merger([(list, ['append_unique'])], ['override'], ['override'])


def dm():
    return Merger([(list, ['append_unique']), (dict, ['merge'])], ['override'], ['override'])


class P:
    __hash__ = None

    def __init__(self, x):
        self.x = x

    def __eq__(self, other):
        if isinstance(other, P):
            return self.x == other.x
        return NotImplemented


class H:
    def __init__(self, x):
        self.x = x

    def __eq__(self, other):
        if isinstance(other, H):
            return self.x == other.x
        return NotImplemented

    def __hash__(self):
        return hash(self.x)


class Same(P):
    def __repr__(self):
        return 'same'

    __str__ = __repr__


class SameH(H):
    def __repr__(self):
        return 'same'

    __str__ = __repr__


class Wildcard:
    __hash__ = None

    def __eq__(self, other):
        return True


class Never:
    __hash__ = None

    def __eq__(self, other):
        return False

    def __ne__(self, other):
        return True


class NeverH:
    def __eq__(self, other):
        return False

    def __ne__(self, other):
        return True

    def __hash__(self):
        return 7


class L(list):
    def __repr__(self):
        return 'L!'

    __str__ = __repr__


Point = namedtuple('Point', 'x y')


def assert_dropped(base_items, incoming):
    base_items = list(base_items)
    result = lm().merge(list(base_items), list(incoming))
    assert len(result) == len(base_items)
    for got, expected in zip(result, base_items):
        assert got is expected


def both_ways(a, b):
    assert_dropped([a], [b])
    assert_dropped([b], [a])


def test_s1_numeric_values_in_dicts_either_direction():
    pairs = [
        ({'v': 1}, {'v': 1.0}),
        ({'v': True}, {'v': 1}),
        ({'v': 1.0}, {'v': True}),
        ({'v': 0, 'w': 2}, {'w': 2.0, 'v': False}),
    ]
    for a, b in pairs:
        both_ways(a, b)


def test_s1_numeric_keys_either_direction():
    pairs = [
        ({1: 'a'}, {1.0: 'a'}),
        ({1.0: 'a'}, {True: 'a'}),
        ({True: 'a', 'k': 0}, {'k': 0.0, 1: 'a'}),
    ]
    for a, b in pairs:
        both_ways(a, b)


def test_s1_numeric_spelling_deep_inside():
    a = {'a': [{'b': {'c': (1, {'d': [1, {'e': 0}]})}}]}
    b = {'a': [{'b': {'c': (1.0, {'d': [True, {'e': 0.0}]})}}]}
    assert a == b
    both_ways(a, b)


def test_s1_dict_order_at_several_levels():
    a = {'o': {'x': {'p': 1, 'q': [{'r': 1, 's': 2}]}, 'y': 3}, 'z': 0}
    b = {'z': 0, 'o': {'y': 3, 'x': {'q': [{'s': 2, 'r': 1}], 'p': 1}}}
    assert a == b
    both_ways(a, b)


def test_s1_sets_built_in_different_order():
    s1 = set()
    s2 = set()
    for i in [1, 9, 17, 25, 33]:
        s1.add(i)
    for i in [33, 25, 17, 9, 1]:
        s2.add(i)
    t1 = set()
    t2 = set()
    for w in ['alpha', 'beta', 'gamma', 'delta']:
        t1.add(w)
    for w in ['delta', 'gamma', 'beta', 'alpha']:
        t2.add(w)
    a = {'s': s1, 'f': frozenset(t1), 'l': [s1, t1]}
    b = {'l': [s2, t2], 'f': frozenset(t2), 's': s2}
    assert a == b
    both_ways(a, b)


def test_s1_list_items_numeric_spelling():
    both_ways([1, 2, 3], [1.0, 2.0, 3.0])
    both_ways([0, 1], [False, True])
    both_ways([[1], {'a': 2}], [[1.0], {'a': 2.0}])


def test_s1_tuples_with_unhashable_members():
    both_ways(({'a': 1}, [2]), ({'a': 1.0}, [2.0]))
    both_ways(({'b': 1, 'c': 2},), ({'c': 2, 'b': 1},))


def test_s2_decimal_fraction_complex():
    both_ways({'d': Decimal('1.5'), 'f': Fraction(1, 2)}, {'f': 0.5, 'd': 1.5})
    both_ways({'c': 1 + 0j}, {'c': 1})
    both_ways(Decimal('2'), 2.0)
    both_ways([Fraction(3, 1)], [3])


def test_s2_mapping_subclasses():
    both_ways(OrderedDict([('a', 1), ('b', 2)]), {'b': 2, 'a': 1})
    both_ways({'a': 1}, defaultdict(int, {'a': 1.0}))
    both_ways(Counter({'x': 2}), {'x': 2.0})
    both_ways({'k': OrderedDict([('b', 2), ('a', 1)])}, {'k': {'a': 1, 'b': 2}})


def test_s2_list_subclass_with_custom_repr():
    both_ways([1, 2], L([1, 2]))
    both_ways({'k': [1]}, {'k': L([1.0])})


def test_s2_namedtuple_and_tuple():
    both_ways({'p': (1, 2)}, {'p': Point(1, 2)})
    both_ways((1, [2]), Point(1, [2.0]))


def test_s2_set_and_frozenset():
    both_ways(frozenset({1, 2}), {2, 1})
    both_ways({'s': {1, 2}}, {'s': frozenset({2, 1})})
    both_ways([{1}], [frozenset({1.0})])


def test_s2_bytes_and_bytearray():
    both_ways(b'ab', bytearray(b'ab'))
    both_ways({'b': b'ab'}, {'b': bytearray(b'ab')})
    both_ways([b'x'], [bytearray(b'x')])


def test_s2_timezone_aware_datetimes():
    dt1 = datetime(2020, 1, 1, 12, tzinfo=timezone.utc)
    dt2 = datetime(2020, 1, 1, 13, tzinfo=timezone(timedelta(hours=1)))
    assert dt1 == dt2
    both_ways(dt1, dt2)
    both_ways({'t': dt1}, {'t': dt2})
    both_ways(([dt1],), ([dt2],))


def test_s2_unhashable_custom_eq_top_level():
    both_ways(P(1), P(1))
    both_ways(P(1), P(1.0))


def test_s2_custom_eq_inside_containers():
    both_ways({'h': H(5)}, {'h': H(5)})
    both_ways([H(5)], [H(5.0)])
    both_ways((H(1), [H(2)]), (H(1), [H(2)]))
    both_ways({'p': [P(1)]}, {'p': [P(1.0)]})


def test_s2_equality_to_any_single_base_item_is_enough():
    base = [1, 'x', {'a': 1}, [{'b': 2}], P(3), H(4)]
    incoming = [[{'b': 2.0}], {'a': True}, P(3.0), 1.0, H(4)]
    assert_dropped(base, incoming)


def test_s2_custom_eq_against_builtin_on_either_side():
    assert_dropped([{'a': 1}], [Wildcard()])
    w = Wildcard()
    assert_dropped([w], [{'a': 5}])
    assert_dropped([w], [[1, 2]])


def test_s2_shared_nan_inside_separate_containers():
    n = float('nan')
    a = {'v': n}
    b = {'v': n}
    assert a == b
    both_ways(a, b)
    both_ways([n], [n])


def test_s3_same_nan_object_is_duplicate():
    n = float('nan')
    assert_dropped([n], [n])
    assert_dropped([1, n, 'a'], [n])


def test_s3_same_never_equal_object_is_duplicate():
    x = Never()
    y = NeverH()
    assert_dropped([x], [x])
    assert_dropped([y], [y])
    assert_dropped([{'a': 1}, x, y], [y, x])


def test_s3_separate_nans_are_not_duplicates():
    n1 = float('nan')
    n2 = float('nan')
    assert n1 is not n2
    result = lm().merge([n1], [n2])
    assert len(result) == 2
    assert result[0] is n1
    assert math.isnan(result[1])


def test_s3_separate_never_equal_items_are_not_duplicates():
    n1 = float('nan')
    n2 = float('nan')
    result = lm().merge([{'v': n1}], [{'v': n2}])
    assert len(result) == 2
    result = lm().merge([[n1]], [[n2]])
    assert len(result) == 2
    a = Never()
    result = lm().merge([a], [Never()])
    assert len(result) == 2
    assert result[0] is a
    b = NeverH()
    result = lm().merge([b], [NeverH()])
    assert len(result) == 2


def test_s4_issue_examples():
    result = lm().merge([{'v': 1}], [{'v': '1'}])
    assert result == [{'v': 1}, {'v': '1'}]
    assert isinstance(result[1]['v'], str)
    result = lm().merge([[1]], [(1,)])
    assert len(result) == 2
    assert type(result[0]) is list
    assert type(result[1]) is tuple
    result = lm().merge([(1,)], [[1]])
    assert len(result) == 2
    assert type(result[1]) is list


def test_s4_string_spelling_collisions():
    result = lm().merge([{'a': '1,b:2'}], [{'a': 1, 'b': 2}])
    assert result == [{'a': '1,b:2'}, {'a': 1, 'b': 2}]
    result = lm().merge([{'a': '1'}], [{'a': 1}])
    assert result == [{'a': '1'}, {'a': 1}]
    result = lm().merge([{'k': [1, 2]}], [{'k': '[1, 2]'}])
    assert len(result) == 2


def test_s4_lookalike_types_are_appended():
    result = lm().merge(['x'], [b'x', ['x'], ('x',), {'x'}])
    assert len(result) == 5
    assert [type(v) for v in result] == [str, bytes, list, tuple, set]


def test_s4_same_repr_different_values():
    a = Same(1)
    result = lm().merge([a], [Same(2)])
    assert len(result) == 2
    assert result[0] is a
    assert result[1].x == 2
    result = lm().merge([SameH(1)], [SameH(2)])
    assert len(result) == 2
    assert result[1].x == 2
    result = lm().merge([{'s': Same(1)}], [{'s': Same(2)}])
    assert len(result) == 2


def test_s4_nearby_numbers_are_appended():
    result = lm().merge([{'v': 0.1 + 0.2}], [{'v': 0.3}])
    assert len(result) == 2
    result = lm().merge([{'v': 1}], [{'v': 1.5}])
    assert result == [{'v': 1}, {'v': 1.5}]
    result = lm().merge([Decimal('0.1')], [0.1])
    assert len(result) == 2


def test_s4_not_equal_to_any_of_several_base_items():
    base = [{'a': 1}, {'b': 2}, [1]]
    result = lm().merge(list(base), [{'a': 1, 'b': 2}, [1, 1]])
    assert result == [{'a': 1}, {'b': 2}, [1], {'a': 1, 'b': 2}, [1, 1]]


def test_s5_base_repeats_and_identity_kept():
    a1 = {'a': 1}
    a2 = {'a': 1}
    b = [2]
    base = [a1, a2, b, a1]
    result = lm().merge(list(base), [{'a': 1.0}, [2.0], {'a': True}])
    assert len(result) == 4
    for got, expected in zip(result, base):
        assert got is expected


def test_s5_new_items_follow_in_incoming_order():
    a = {'a': 1}
    result = lm().merge([a], [{'z': 1}, {'a': 1.0}, {'b': 1}, [1], {'m': 1}])
    assert result == [{'a': 1}, {'z': 1}, {'b': 1}, [1], {'m': 1}]
    assert result[0] is a


def test_s5_empty_lists():
    assert lm().merge([], [{'a': 1}, {'b': 2}]) == [{'a': 1}, {'b': 2}]
    a = {'a': 1}
    result = lm().merge([a], [])
    assert len(result) == 1 and result[0] is a
    assert lm().merge([], []) == []


def test_s5_lists_nested_in_dicts():
    inner = {'v': 1}
    base = {'k': [inner], 'other': 1}
    result = dm().merge(base, {'k': [{'v': 1.0}, {'v': '1'}, {'v': True}]})
    assert len(result['k']) == 2
    assert result['k'][0] is inner
    assert result['k'][1] == {'v': '1'}
    assert result['other'] == 1


def test_s5_deeply_nested_dict_lists_and_several_keys():
    p = P(1)
    s = {'s': {1, 2}}
    base = {'a': {'b': {'c': [s, p]}}, 'x': [{'v': 1}], 'y': [{'w': 1}]}
    incoming = {'a': {'b': {'c': [{'s': frozenset({2, 1})}, P(1.0), {'new': True}]}}, 'x': [{'w': 1}], 'y': [{'w': 1.0}]}
    result = dm().merge(base, incoming)
    c = result['a']['b']['c']
    assert len(c) == 3
    assert c[0] is s and c[1] is p
    assert c[2] == {'new': True}
    assert result['x'] == [{'v': 1}, {'w': 1}]
    assert len(result['y']) == 1


def test_s5_no_state_between_merges():
    merger = lm()
    assert len(merger.merge([{'v': 1}], [{'v': 1.0}])) == 1
    result = merger.merge([{'w': 1}], [{'v': 1}])
    assert result == [{'w': 1}, {'v': 1}]
    assert merger.merge([], [{'v': 1}]) == [{'v': 1}]
    assert len(merger.merge([{'v': 1.0}], [{'v': 1}])) == 1


def test_s6_self_containing_dict_same_object():
    d = {'name': 'loop'}
    d['self'] = d
    result = lm().merge([d], [d])
    assert len(result) == 1 and result[0] is d
    result = lm().merge([1, d], [d, 2])
    assert len(result) == 3
    assert result[0] == 1 and result[1] is d and result[2] == 2


def test_s6_self_containing_list_same_object():
    lst = [1]
    lst.append(lst)
    result = lm().merge([lst], [lst])
    assert len(result) == 1 and result[0] is lst
    result = lm().merge(['a', lst], [lst, [1, 2]])
    assert len(result) == 3
    assert result[1] is lst
    assert result[2] == [1, 2]


def test_s6_self_containing_with_unrelated_items():
    d = {'name': 'loop'}
    d['self'] = d
    result = lm().merge([d], [{'name': 'loop'}, 5, 'loop'])
    assert len(result) == 4
    assert result[0] is d
    assert result[1] == {'name': 'loop'}
    assert result[2] == 5 and result[3] == 'loop'
    other = {'name': 'loop'}
    result = lm().merge([other, 5], [d])
    assert len(result) == 3
    assert result[0] is other
    assert result[2]['name'] == 'loop'


def test_s6_self_containing_inside_dict_merge():
    d = {'name': 'loop'}
    d['self'] = d
    base = {'k': [d]}
    result = dm().merge(base, {'k': [d, {'x': 1}]})
    assert len(result['k']) == 2
    assert result['k'][0] is d
    assert result['k'][1] == {'x': 1}
