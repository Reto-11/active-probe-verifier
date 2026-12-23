import datetime as dt
from collections import OrderedDict, defaultdict
from decimal import Decimal
from fractions import Fraction

import pytest

from deepmerge import Merger


def make_merger():
    return Merger([(list, ["append_unique"])], ["override"], ["override"])


def merge(base, nxt):
    return make_merger().merge(base, nxt)


class Box:
    """Unhashable, value-equal."""

    __hash__ = None

    def __init__(self, v):
        self.v = v

    def __eq__(self, other):
        return isinstance(other, Box) and self.v == other.v

    def __repr__(self):
        return f"Box({self.v!r})"


class HBox:
    """Equal by value but hash is identity based (violates the hash contract)."""

    def __init__(self, v):
        self.v = v

    def __eq__(self, other):
        return isinstance(other, HBox) and self.v == other.v

    def __hash__(self):
        return id(self)

    def __repr__(self):
        return f"HBox({id(self)})"


class ConstHash:
    def __init__(self, v):
        self.v = v

    def __eq__(self, other):
        return isinstance(other, ConstHash) and self.v == other.v

    def __hash__(self):
        return 0


class SameRepr:
    def __init__(self, v):
        self.v = v

    def __eq__(self, other):
        return isinstance(other, SameRepr) and self.v == other.v

    def __hash__(self):
        return hash(self.v)

    def __repr__(self):
        return "SameRepr"

    __str__ = __repr__


class NeverEqual:
    def __eq__(self, other):
        return False

    def __ne__(self, other):
        return True

    __hash__ = object.__hash__


class AnyEq:
    def __eq__(self, other):
        return True

    __hash__ = None


UTC = dt.timezone.utc
PLUS1 = dt.timezone(dt.timedelta(hours=1))

EQUAL_PAIRS = [
    pytest.param({"v": 1}, {"v": 1.0}, id="dict-int-float"),
    pytest.param(1, 1.0, id="int-float"),
    pytest.param(True, 1, id="bool-int"),
    pytest.param(0, False, id="zero-false"),
    pytest.param(0.0, -0.0, id="zero-negzero"),
    pytest.param(1, complex(1, 0), id="int-complex"),
    pytest.param(Decimal(1), 1, id="decimal-int"),
    pytest.param(Fraction(1, 2), 0.5, id="fraction-float"),
    pytest.param([1, 2], [1.0, 2.0], id="list-numbers"),
    pytest.param((1, 2), (1.0, 2.0), id="tuple-numbers"),
    pytest.param(([1],), ([1.0],), id="tuple-with-unhashable"),
    pytest.param({1}, frozenset({1}), id="set-frozenset"),
    pytest.param({"s": {1, 2}}, {"s": frozenset({2, 1})}, id="nested-set"),
    pytest.param({"n": {"x": 1, "y": 2}}, {"n": {"y": 2, "x": 1}}, id="dict-order"),
    pytest.param({1: "a", "b": 2}, {"b": 2.0, 1.0: "a"}, id="mixed-key-types"),
    pytest.param(OrderedDict(a=1, b=2), {"b": 2, "a": 1}, id="ordereddict-dict"),
    pytest.param(defaultdict(int, a=1), {"a": 1.0}, id="defaultdict-dict"),
    pytest.param(range(3), range(0, 3), id="range"),
    pytest.param(Box(1), Box(1.0), id="unhashable-class"),
    pytest.param({"k": [Box(1)]}, {"k": [Box(1.0)]}, id="nested-unhashable-class"),
    pytest.param(HBox(1), HBox(1.0), id="bad-hash-class"),
    pytest.param({"k": HBox(2)}, {"k": HBox(2)}, id="bad-hash-class-nested"),
    pytest.param(ConstHash(3), ConstHash(3.0), id="const-hash-class"),
    pytest.param(
        {"t": dt.datetime(2020, 1, 1, 12, tzinfo=UTC)},
        {"t": dt.datetime(2020, 1, 1, 13, tzinfo=PLUS1)},
        id="datetime-tz",
    ),
    pytest.param(
        [dt.timedelta(seconds=60)], [dt.timedelta(minutes=1)], id="timedelta"
    ),
    pytest.param(AnyEq(), 5, id="anyeq"),
]


@pytest.mark.parametrize("a,b", EQUAL_PAIRS)
def test_equal_items_are_duplicates_a_in_base(a, b):
    result = merge([a], [b])
    assert len(result) == 1
    assert result[0] is a


@pytest.mark.parametrize("a,b", EQUAL_PAIRS)
def test_equal_items_are_duplicates_b_in_base(a, b):
    result = merge([b], [a])
    assert len(result) == 1
    assert result[0] is b


def test_reported_case_exact():
    assert merge([{"v": 1}], [{"v": 1.0}]) == [{"v": 1}]


def test_dropped_duplicate_keeps_base_type():
    r = merge([1], [1.0])
    assert type(r[0]) is int
    r = merge([1.0], [1])
    assert type(r[0]) is float


NOT_EQUAL_PAIRS = [
    pytest.param({"v": 1}, {"v": "1"}, id="int-vs-str-in-dict"),
    pytest.param([1], (1,), id="list-vs-tuple"),
    pytest.param(1, "1", id="int-vs-str"),
    pytest.param(b"a", "a", id="bytes-vs-str"),
    pytest.param({1: "a"}, {"1": "a"}, id="key-types"),
    pytest.param({"a": 1}, {"a": 2}, id="different-values"),
    pytest.param({"a": 1}, {"a": 1, "b": 2}, id="extra-key"),
    pytest.param(-1, -2, id="hash-collision-ints"),
    pytest.param([1, 2], [2, 1], id="list-order"),
    pytest.param(
        OrderedDict(a=1, b=2), OrderedDict(b=2, a=1), id="ordereddict-order"
    ),
    pytest.param(Box(1), Box(2), id="unhashable-class-diff"),
    pytest.param(ConstHash(1), ConstHash(2), id="same-hash-diff"),
    pytest.param(SameRepr(1), SameRepr(2), id="same-repr-diff"),
    pytest.param(Box(1), {"v": 1}, id="class-vs-dict"),
    pytest.param(None, 0, id="none-vs-zero"),
    pytest.param("", [], id="empty-str-vs-list"),
    pytest.param({"a": [1, {"b": 2}]}, {"a": [1, {"b": 3}]}, id="deep-diff"),
    pytest.param({1, 2}, [1, 2], id="set-vs-list"),
]


@pytest.mark.parametrize("a,b", NOT_EQUAL_PAIRS)
def test_non_equal_items_are_appended(a, b):
    r = merge([a], [b])
    assert len(r) == 2
    assert r[0] is a
    assert r[1] is b


@pytest.mark.parametrize("a,b", NOT_EQUAL_PAIRS)
def test_non_equal_items_are_appended_reversed(a, b):
    r = merge([b], [a])
    assert len(r) == 2
    assert r[0] is b
    assert r[1] is a


def test_nan_same_object_is_duplicate():
    n = float("nan")
    r = merge([n], [n])
    assert len(r) == 1
    assert r[0] is n


def test_nan_separate_objects_are_not_duplicates():
    r = merge([float("nan")], [float("nan")])
    assert len(r) == 2


def test_nan_same_object_inside_containers_is_duplicate():
    n = float("nan")
    assert len(merge([{"v": n}], [{"v": n}])) == 1
    assert len(merge([[n]], [[n]])) == 1
    assert len(merge([(n,)], [(n,)])) == 1


def test_nan_separate_objects_inside_containers_not_duplicates():
    assert len(merge([{"v": float("nan")}], [{"v": float("nan")}])) == 2
    assert len(merge([[float("nan")]], [[float("nan")]])) == 2


def test_never_equal_same_object_is_duplicate():
    x = NeverEqual()
    r = merge([x], [x])
    assert len(r) == 1 and r[0] is x


def test_never_equal_different_objects_not_duplicates():
    x, y = NeverEqual(), NeverEqual()
    r = merge([x], [y])
    assert len(r) == 2
    assert r[0] is x and r[1] is y


def test_same_object_in_both_lists_unhashable():
    b = Box(1)
    r = merge([b], [b])
    assert len(r) == 1 and r[0] is b


def test_base_order_and_repeats_preserved():
    assert merge([1, 1, 2, 2, 1], [3]) == [1, 1, 2, 2, 1, 3]


def test_base_repeats_preserved_when_incoming_duplicate():
    r = merge([1, 1], [1.0])
    assert r == [1, 1]
    assert len(r) == 2


def test_base_items_kept_by_identity():
    base = [Box(1), {"a": 1}, HBox(2), [3]]
    originals = list(base)
    r = merge(base, [Box(9)])
    assert len(r) == 5
    for i, o in enumerate(originals):
        assert r[i] is o


def test_new_items_follow_in_incoming_order():
    r = merge([1], [5, 3, 1.0, 4, True, 2])
    assert r == [1, 5, 3, 4, 2]


def test_new_items_appended_by_identity():
    new = [Box(5), Box(6)]
    r = merge([Box(1)], new)
    assert r[1] is new[0]
    assert r[2] is new[1]


def test_mixed_duplicates_and_new():
    base = [{"v": 1}, "a", (1, [2])]
    incoming = [{"v": 1.0}, "b", (1.0, [2.0]), "a", {"v": 2}]
    assert merge(base, incoming) == [{"v": 1}, "a", (1, [2]), "b", {"v": 2}]


def test_empty_lists():
    assert merge([], []) == []
    assert merge([], [1, "a"]) == [1, "a"]
    assert merge([1, "a"], []) == [1, "a"]


def test_empty_containers_as_items():
    assert merge([[], {}], [[], {}, ()]) == [[], {}, ()]


def test_none_items():
    assert merge([None], [None, 0]) == [None, 0]


def test_equal_to_any_item_in_base_not_just_first():
    base = [{"a": 1}, {"b": 2}, {"c": 3}]
    assert merge(base, [{"c": 3.0}]) == [{"a": 1}, {"b": 2}, {"c": 3}]


def test_nested_lists_in_dicts_use_same_rule():
    base = {"a": [{"v": 1}], "b": {"c": [1, 2]}}
    nxt = {"a": [{"v": 1.0}, {"v": 2}], "b": {"c": [2.0, 3]}}
    assert merge(base, nxt) == {"a": [{"v": 1}, {"v": 2}], "b": {"c": [1, 2, 3]}}


def test_nested_list_dict_order_and_class():
    base = {"x": [Box(1), {"n": {"p": 1, "q": 2}}]}
    nxt = {"x": [Box(1.0), {"n": {"q": 2, "p": 1}}, Box(2)]}
    r = merge(base, nxt)
    assert r == {"x": [Box(1), {"n": {"p": 1, "q": 2}}, Box(2)]}


def test_non_list_values_still_override():
    assert merge({"a": 1, "b": [1]}, {"a": 2, "c": 3}) == {"a": 2, "b": [1], "c": 3}


def test_deeply_nested_difference():
    def build(leaf, depth=60):
        x = leaf
        for i in range(depth):
            x = {"k": [x]} if i % 2 else {"k": x}
        return x

    assert len(merge([build(1)], [build(1.0)])) == 1
    assert len(merge([build(1)], [build(2)])) == 2
    assert len(merge([build(Box(1))], [build(Box(1.0))])) == 1


def test_deeply_nested_lists():
    def build(leaf, depth=100):
        x = leaf
        for _ in range(depth):
            x = [x]
        return x

    assert len(merge([build(1)], [build(1.0)])) == 1
    assert len(merge([build(1)], [build("1")])) == 2


def test_same_repr_different_values_both_kept():
    a, b = SameRepr(1), SameRepr(2)
    r = merge([a], [b])
    assert len(r) == 2


def test_different_repr_equal_values_are_duplicates():
    a, b = HBox(1), HBox(1)
    assert repr(a) != repr(b)
    assert len(merge([a], [b])) == 1


def test_hash_collisions_do_not_merge_distinct_items():
    base = [ConstHash(i) for i in range(30)]
    incoming = [ConstHash(i + 0.0) for i in range(60)]
    r = merge(base, incoming)
    assert len(r) == 60
    assert [x.v for x in r[:30]] == list(range(30))
    assert [x.v for x in r[30:]] == [float(i) for i in range(30, 60)]


def test_large_lists():
    base = [{"id": i, "v": i} for i in range(1000)]
    incoming = [{"id": i, "v": float(i)} for i in range(1500)]
    r = merge(base, incoming)
    assert len(r) == 1500
    assert r[:1000] == [{"id": i, "v": i} for i in range(1000)]
    assert all(type(r[i]["v"]) is int for i in range(1000))
    assert r[1000:] == incoming[1000:]


def test_large_unhashable_class_items():
    base = [Box(i) for i in range(500)]
    incoming = [Box(i + 0.0) for i in range(0, 700)]
    r = merge(base, incoming)
    assert len(r) == 700
    for i in range(500):
        assert r[i] is base[i]


def test_large_all_new_keeps_order():
    base = list(range(300))
    incoming = [str(i) for i in range(300)]
    assert merge(base, incoming) == base + incoming


def test_self_containing_dict_same_object():
    d = {}
    d["self"] = d
    r = merge([d], [d])
    assert len(r) == 1 and r[0] is d


def test_self_containing_dict_in_base_unrelated_incoming():
    d = {}
    d["self"] = d
    r = merge([d, 1], [2, "x", [1]])
    assert len(r) == 5
    assert r[0] is d
    assert r[1:] == [1, 2, "x", [1]]


def test_self_containing_dict_in_incoming_unrelated_base():
    d = {}
    d["self"] = d
    r = merge([1, "x", [1]], [d])
    assert len(r) == 4
    assert r[3] is d


def test_self_containing_list():
    lst = []
    lst.append(lst)
    r = merge([lst], [lst])
    assert len(r) == 1 and r[0] is lst
    r = merge([1, "a"], [lst])
    assert len(r) == 3 and r[2] is lst
    r = merge([lst], [1, {"a": 1}])
    assert len(r) == 3 and r[0] is lst


def test_self_containing_item_with_other_equal_items():
    d = {}
    d["self"] = d
    r = merge([d, {"v": 1}], [d, {"v": 1.0}, {"v": 2}])
    assert len(r) == 3
    assert r[0] is d
    assert r[1] == {"v": 1}
    assert r[2] == {"v": 2}


def test_anyeq_in_incoming_matches_base_item():
    # equality is symmetric via reflection, so the result must not depend on side
    r = merge([5], [AnyEq()])
    assert r == [5]


def test_merger_reusable_across_calls():
    m = make_merger()
    assert m.merge([{"v": 1}], [{"v": 1.0}]) == [{"v": 1}]
    assert m.merge([{"v": 1}], [{"v": 2.0}]) == [{"v": 1}, {"v": 2.0}]
    assert m.merge([{"v": 1}], [{"v": 1.0}]) == [{"v": 1}]
