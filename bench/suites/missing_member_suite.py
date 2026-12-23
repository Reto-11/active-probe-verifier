import collections
from collections import defaultdict, OrderedDict, Counter, UserDict
from collections.abc import Mapping

import pytest

from jsonpointer import resolve_pointer, JsonPointer, JsonPointerException


SENTINEL = object()


class MissingReturns(dict):
    def __missing__(self, key):
        return "from-missing"


class MissingRaisesValueError(dict):
    def __missing__(self, key):
        raise ValueError("boom")


class MissingStores(dict):
    def __missing__(self, key):
        self[key] = "stored"
        return "stored"


class LenientMapping(Mapping):
    """Mapping whose __getitem__ never fails but which reports keys as absent."""

    def __init__(self, data):
        self._d = dict(data)
        self.getitem_calls = 0

    def __getitem__(self, key):
        self.getitem_calls += 1
        return self._d.get(key, "fabricated")

    def __contains__(self, key):
        return key in self._d

    def __iter__(self):
        return iter(self._d)

    def __len__(self):
        return len(self._d)


class Indexable:
    """Not a mapping or sequence, only supports []."""

    def __init__(self, data):
        self._data = data

    def __getitem__(self, key):
        return self._data[key]


# ---------- reported case ----------

def test_reported_case_returns_default():
    doc = defaultdict(dict)
    assert resolve_pointer(doc, "/missing", None) is None


def test_reported_case_doc_unchanged():
    doc = defaultdict(dict)
    resolve_pointer(doc, "/missing", None)
    assert dict(doc) == {}
    assert len(doc) == 0
    assert "missing" not in doc


def test_missing_without_default_raises():
    doc = defaultdict(dict)
    with pytest.raises(JsonPointerException):
        resolve_pointer(doc, "/missing")
    assert dict(doc) == {}


def test_repeated_lookups_never_grow_doc():
    doc = defaultdict(list)
    for i in range(50):
        assert resolve_pointer(doc, "/k%d" % i, "d") == "d"
    assert len(doc) == 0


@pytest.mark.parametrize("default", [None, 0, "", [], {}, False, "dflt", 42])
def test_default_value_returned_as_is(default):
    doc = defaultdict(dict)
    result = resolve_pointer(doc, "/nope", default)
    assert result == default
    assert type(result) is type(default)
    assert len(doc) == 0


def test_default_identity_preserved():
    doc = defaultdict(dict)
    marker = object()
    assert resolve_pointer(doc, "/x", marker) is marker
    assert len(doc) == 0


@pytest.mark.parametrize("factory", [dict, list, int, str, set, lambda: "x"])
def test_various_factories(factory):
    doc = defaultdict(factory)
    assert resolve_pointer(doc, "/zzz", SENTINEL) is SENTINEL
    assert dict(doc) == {}
    with pytest.raises(JsonPointerException):
        resolve_pointer(doc, "/zzz")
    assert dict(doc) == {}


# ---------- nested ----------

def test_nested_missing_intermediate():
    doc = defaultdict(lambda: defaultdict(dict))
    assert resolve_pointer(doc, "/a/b/c", None) is None
    assert len(doc) == 0


def test_nested_missing_intermediate_raises():
    doc = defaultdict(lambda: defaultdict(dict))
    with pytest.raises(JsonPointerException):
        resolve_pointer(doc, "/a/b")
    assert len(doc) == 0


def test_nested_present_parent_missing_last():
    inner = defaultdict(list)
    inner["have"] = [1]
    doc = defaultdict(dict)
    doc["a"] = inner
    assert resolve_pointer(doc, "/a/missing", "d") == "d"
    assert dict(inner) == {"have": [1]}
    assert list(doc) == ["a"]


def test_defaultdict_inside_plain_dict():
    inner = defaultdict(int)
    doc = {"a": {"b": inner}}
    assert resolve_pointer(doc, "/a/b/c", None) is None
    assert dict(inner) == {}
    assert doc == {"a": {"b": inner}}


def test_defaultdict_inside_list():
    inner = defaultdict(int)
    doc = [1, inner]
    assert resolve_pointer(doc, "/1/x", "d") == "d"
    assert dict(inner) == {}


def test_missing_step_after_list_in_defaultdict():
    doc = defaultdict(list)
    doc["l"] = [1, 2]
    assert resolve_pointer(doc, "/l/5", "d") == "d"
    assert resolve_pointer(doc, "/other/0", "d") == "d"
    assert list(doc) == ["l"]
    assert doc["l"] == [1, 2]


# ---------- present members unchanged ----------

def test_present_member_of_defaultdict():
    doc = defaultdict(dict)
    doc["a"] = {"b": 1}
    assert resolve_pointer(doc, "/a/b") == 1
    assert resolve_pointer(doc, "/a") == {"b": 1}


@pytest.mark.parametrize("value", [None, 0, "", [], {}, False, 0.0, (), 5])
def test_present_falsy_values_resolve(value):
    doc = defaultdict(lambda: "FACTORY")
    doc["k"] = value
    result = resolve_pointer(doc, "/k", SENTINEL)
    assert result == value
    assert result is not SENTINEL
    assert resolve_pointer(doc, "/k") == value


def test_present_none_with_default_returns_none():
    doc = defaultdict(dict, {"k": None})
    assert resolve_pointer(doc, "/k", "default") is None


def test_present_key_that_was_set_by_factory_before():
    doc = defaultdict(dict)
    doc["made"]  # explicit user access creates it
    assert resolve_pointer(doc, "/made", None) == {}
    assert resolve_pointer(doc, "/made/x", "d") == "d"
    assert list(doc) == ["made"]


def test_root_pointer_returns_doc():
    doc = defaultdict(dict)
    assert resolve_pointer(doc, "") is doc
    assert len(doc) == 0


def test_plain_dict_behaviour():
    doc = {"a": {"b": [10, 20]}, "": 7, "x/y": 8, "m~n": 9}
    assert resolve_pointer(doc, "/a/b/1") == 20
    assert resolve_pointer(doc, "/") == 7
    assert resolve_pointer(doc, "/x~1y") == 8
    assert resolve_pointer(doc, "/m~0n") == 9
    assert resolve_pointer(doc, "/a/zz", "d") == "d"
    with pytest.raises(JsonPointerException):
        resolve_pointer(doc, "/a/zz")
    assert doc == {"a": {"b": [10, 20]}, "": 7, "x/y": 8, "m~n": 9}


def test_empty_and_escaped_keys_missing_in_defaultdict():
    doc = defaultdict(dict)
    assert resolve_pointer(doc, "/", "d") == "d"
    assert resolve_pointer(doc, "/a~1b", "d") == "d"
    assert resolve_pointer(doc, "/a~0b", "d") == "d"
    assert len(doc) == 0


def test_escaped_keys_present_in_defaultdict():
    doc = defaultdict(dict)
    doc["a/b"] = 1
    doc["a~b"] = 2
    doc[""] = 3
    assert resolve_pointer(doc, "/a~1b") == 1
    assert resolve_pointer(doc, "/a~0b") == 2
    assert resolve_pointer(doc, "/") == 3


def test_numeric_string_key_in_defaultdict():
    doc = defaultdict(dict)
    assert resolve_pointer(doc, "/0", "d") == "d"
    assert len(doc) == 0
    doc["0"] = "zero"
    assert resolve_pointer(doc, "/0") == "zero"


# ---------- other mappings with __missing__ ----------

def test_counter_missing_not_zero():
    doc = Counter()
    assert resolve_pointer(doc, "/x", None) is None
    assert dict(doc) == {}
    with pytest.raises(JsonPointerException):
        resolve_pointer(doc, "/x")


def test_counter_present_zero():
    doc = Counter({"x": 0})
    assert resolve_pointer(doc, "/x", None) == 0


def test_dict_subclass_missing_returns_value():
    doc = MissingReturns(a=1)
    assert resolve_pointer(doc, "/b", None) is None
    with pytest.raises(JsonPointerException):
        resolve_pointer(doc, "/b")
    assert resolve_pointer(doc, "/a") == 1
    assert dict(doc) == {"a": 1}


def test_dict_subclass_missing_stores_value():
    doc = MissingStores()
    assert resolve_pointer(doc, "/b", "d") == "d"
    assert dict(doc) == {}
    with pytest.raises(JsonPointerException):
        resolve_pointer(doc, "/b/c")
    assert dict(doc) == {}


def test_dict_subclass_missing_raises_other_error():
    doc = MissingRaisesValueError(a=1)
    assert resolve_pointer(doc, "/zzz", "d") == "d"
    with pytest.raises(JsonPointerException):
        resolve_pointer(doc, "/zzz")
    assert resolve_pointer(doc, "/a") == 1


def test_ordered_dict():
    doc = OrderedDict([("a", 1)])
    assert resolve_pointer(doc, "/a") == 1
    assert resolve_pointer(doc, "/b", "d") == "d"
    assert list(doc) == ["a"]


def test_nested_missing_subclass_in_chain():
    doc = {"a": MissingReturns(x={"y": 1})}
    assert resolve_pointer(doc, "/a/x/y") == 1
    assert resolve_pointer(doc, "/a/q/y", "d") == "d"
    assert resolve_pointer(doc, "/a/x/q", "d") == "d"
    assert set(doc["a"]) == {"x"}


def test_lenient_abstract_mapping_missing_is_missing():
    doc = LenientMapping({"a": 1})
    assert resolve_pointer(doc, "/a") == 1
    assert resolve_pointer(doc, "/b", "d") == "d"
    with pytest.raises(JsonPointerException):
        resolve_pointer(doc, "/b")


def test_userdict_present_and_missing():
    doc = UserDict({"a": {"b": 2}})
    assert resolve_pointer(doc, "/a/b") == 2
    assert resolve_pointer(doc, "/a/c", "d") == "d"
    assert resolve_pointer(doc, "/c", "d") == "d"
    assert dict(doc.data) == {"a": {"b": 2}}


# ---------- non-mapping indexable objects, sequences ----------

def test_custom_indexable_object_present():
    doc = Indexable({"a": Indexable({"b": 5})})
    assert resolve_pointer(doc, "/a/b") == 5


def test_custom_indexable_object_missing():
    doc = Indexable({"a": 1})
    assert resolve_pointer(doc, "/zz", "d") == "d"
    with pytest.raises(JsonPointerException):
        resolve_pointer(doc, "/zz")


def test_custom_indexable_inside_defaultdict():
    doc = defaultdict(dict)
    doc["o"] = Indexable({"k": [1, 2, 3]})
    assert resolve_pointer(doc, "/o/k/2") == 3
    assert resolve_pointer(doc, "/o/nope", "d") == "d"
    assert list(doc) == ["o"]


def test_list_indexing():
    doc = {"l": [10, 20, 30]}
    assert resolve_pointer(doc, "/l/0") == 10
    assert resolve_pointer(doc, "/l/2") == 30
    assert resolve_pointer(doc, "/l/3", "d") == "d"
    with pytest.raises(JsonPointerException):
        resolve_pointer(doc, "/l/3")
    assert doc == {"l": [10, 20, 30]}


def test_tuple_and_string_indexing_still_works():
    assert resolve_pointer({"t": (1, 2)}, "/t/1") == 2
    assert resolve_pointer({"t": (1, 2)}, "/t/9", "d") == "d"


# ---------- class interface ----------

def test_jsonpointer_resolve_does_not_modify():
    doc = defaultdict(dict)
    p = JsonPointer("/a/b")
    assert p.resolve(doc, "d") == "d"
    with pytest.raises(JsonPointerException):
        p.resolve(doc)
    assert len(doc) == 0


def test_jsonpointer_get_does_not_modify():
    doc = defaultdict(dict)
    assert JsonPointer("/a").get(doc, "d") == "d"
    assert len(doc) == 0


def test_jsonpointer_walk_missing_raises_and_no_change():
    doc = defaultdict(dict)
    with pytest.raises(JsonPointerException):
        JsonPointer("/a").walk(doc, "a")
    assert len(doc) == 0


# ---------- larger inputs ----------

def test_large_defaultdict():
    doc = defaultdict(dict)
    for i in range(5000):
        doc["k%d" % i] = {"v": i}
    assert resolve_pointer(doc, "/k4999/v") == 4999
    assert resolve_pointer(doc, "/k0/v") == 0
    assert resolve_pointer(doc, "/k5000/v", "d") == "d"
    assert resolve_pointer(doc, "/k10/w", "d") == "d"
    assert len(doc) == 5000
    assert doc["k10"] == {"v": 10}


def test_many_missing_lookups_on_large_doc():
    doc = defaultdict(list)
    for i in range(1000):
        assert resolve_pointer(doc, "/m%d/x/y" % i, None) is None
    assert len(doc) == 0


def test_deeply_nested_defaultdicts():
    def make():
        return defaultdict(make)

    root = defaultdict(make)
    node = root
    depth = 100
    for i in range(depth):
        node["n"] = defaultdict(make)
        node = node["n"]
    node["leaf"] = "end"
    ptr = "/n" * depth + "/leaf"
    assert resolve_pointer(root, ptr) == "end"
    assert resolve_pointer(root, "/n" * depth + "/other", "d") == "d"
    assert resolve_pointer(root, "/n" * 50 + "/zzz/n", "d") == "d"
    # the leaf node still only has 'leaf'
    node = root
    for _ in range(depth):
        node = node["n"]
    assert list(node) == ["leaf"]


def test_missing_at_every_depth_leaves_structure_intact():
    doc = defaultdict(dict)
    doc["a"] = defaultdict(dict)
    doc["a"]["b"] = defaultdict(dict)
    doc["a"]["b"]["c"] = 1

    def snapshot(d):
        return {k: snapshot(v) if isinstance(v, dict) else v for k, v in d.items()}

    before = snapshot(doc)
    for ptr in ["/x", "/a/x", "/a/b/x", "/a/b/c/x", "/x/y/z", "/a/x/y"]:
        try:
            resolve_pointer(doc, ptr, None)
        except JsonPointerException:
            pass
    assert snapshot(doc) == before
