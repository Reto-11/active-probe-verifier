import copy
import itertools

import pytest

from bumpversion.utils import set_nested_value


# ---------- reported case and variations ----------

def test_reported_case():
    d = {"tool": {"docs": {"version": {"version": "1.0"}}}}
    set_nested_value(d, "2.0", "tool.docs.version.version")
    assert d == {"tool": {"docs": {"version": {"version": "2.0"}}}}


def test_reported_case_preserves_intermediate_table_identity():
    inner = {"version": "1.0"}
    d = {"tool": {"docs": {"version": inner}}}
    set_nested_value(d, "2.0", "tool.docs.version.version")
    assert d["tool"]["docs"]["version"] is inner
    assert inner == {"version": "2.0"}


def test_plain_path():
    d = {"a": {"b": 1}}
    set_nested_value(d, 2, "a.b")
    assert d == {"a": {"b": 2}}


def test_single_key():
    d = {"a": 1, "b": 2}
    set_nested_value(d, 5, "a")
    assert d == {"a": 5, "b": 2}


def test_single_key_new():
    d = {"a": 1}
    set_nested_value(d, 5, "b")
    assert d == {"a": 1, "b": 5}


def test_same_name_twice():
    d = {"a": {"a": 1}}
    set_nested_value(d, 2, "a.a")
    assert d == {"a": {"a": 2}}


def test_same_name_three_times():
    d = {"a": {"a": {"a": 1}}}
    set_nested_value(d, 2, "a.a.a")
    assert d == {"a": {"a": {"a": 2}}}


def test_same_name_many_times():
    n = 50
    d = current = {}
    for _ in range(n - 1):
        current["x"] = {}
        current = current["x"]
    current["x"] = "old"
    set_nested_value(d, "new", ".".join(["x"] * n))
    cur = d
    for _ in range(n - 1):
        assert set(cur) == {"x"}
        cur = cur["x"]
    assert cur == {"x": "new"}


def test_repeat_name_first_and_last():
    d = {"a": {"b": {"a": 1}}}
    set_nested_value(d, 2, "a.b.a")
    assert d == {"a": {"b": {"a": 2}}}


def test_repeat_name_in_middle_only():
    d = {"a": {"b": {"b": {"c": 1}}}}
    set_nested_value(d, 2, "a.b.b.c")
    assert d == {"a": {"b": {"b": {"c": 2}}}}


def test_repeat_first_and_middle_last_distinct():
    d = {"a": {"a": {"z": 1}}}
    set_nested_value(d, 9, "a.a.z")
    assert d == {"a": {"a": {"z": 9}}}


def test_last_name_equals_earlier_name_with_siblings():
    d = {
        "tool": {
            "version": {"version": "1.0", "other": "keep"},
            "name": "x",
        },
        "version": "top",
    }
    set_nested_value(d, "2.0", "tool.version.version")
    assert d == {
        "tool": {
            "version": {"version": "2.0", "other": "keep"},
            "name": "x",
        },
        "version": "top",
    }


def test_same_name_at_other_levels_untouched():
    d = {"v": {"x": {"v": 1}, "v": {"v": 2}}}
    set_nested_value(d, 3, "v.v.v")
    assert d == {"v": {"v": {"v": 3}}}


def test_alternating_names():
    d = {"a": {"b": {"a": {"b": 1}}}}
    set_nested_value(d, 2, "a.b.a.b")
    assert d == {"a": {"b": {"a": {"b": 2}}}}


def test_last_name_matches_a_middle_name():
    d = {"a": {"b": {"c": {"b": 1}}}}
    set_nested_value(d, 2, "a.b.c.b")
    assert d == {"a": {"b": {"c": {"b": 2}}}}


# ---------- values ----------

@pytest.mark.parametrize("value", [None, 0, "", [], {}, {"k": "v"}, [1, 2], 3.5, True])
def test_various_value_types_repeated_name(value):
    d = {"a": {"a": {"a": "old"}}}
    set_nested_value(d, value, "a.a.a")
    assert d["a"]["a"]["a"] == value
    assert set(d) == {"a"}
    assert set(d["a"]) == {"a"}
    assert set(d["a"]["a"]) == {"a"}


def test_value_is_stored_by_identity():
    v = {"x": 1}
    d = {"a": {"a": 0}}
    set_nested_value(d, v, "a.a")
    assert d["a"]["a"] is v


def test_overwrite_table_at_full_path():
    d = {"a": {"b": {"c": 1}}}
    set_nested_value(d, "s", "a.b")
    assert d == {"a": {"b": "s"}}


def test_add_new_key_in_existing_table_with_repeated_names():
    d = {"a": {"a": {}}}
    set_nested_value(d, 1, "a.a.a")
    assert d == {"a": {"a": {"a": 1}}}


def test_add_new_leaf_name_matching_earlier():
    d = {"tool": {"version": {"x": 1}}}
    set_nested_value(d, "n", "tool.version.version")
    assert d == {"tool": {"version": {"x": 1, "version": "n"}}}


# ---------- errors ----------

def test_missing_first_key_raises_keyerror():
    d = {"a": {"b": 1}}
    before = copy.deepcopy(d)
    with pytest.raises(KeyError):
        set_nested_value(d, 2, "x.b")
    assert d == before


def test_missing_middle_key_raises_keyerror():
    d = {"a": {"b": {"c": 1}}}
    before = copy.deepcopy(d)
    with pytest.raises(KeyError):
        set_nested_value(d, 2, "a.x.c")
    assert d == before


def test_missing_middle_key_with_repeated_last_name():
    d = {"a": {"b": {"c": 1}}}
    before = copy.deepcopy(d)
    with pytest.raises(KeyError):
        set_nested_value(d, 2, "a.x.a")
    assert d == before


def test_missing_middle_key_repeated_name_later():
    d = {"a": {"a": {"c": 1}}}
    before = copy.deepcopy(d)
    with pytest.raises(KeyError):
        set_nested_value(d, 2, "a.a.zz.a")
    assert d == before


def test_missing_key_that_repeats_in_path():
    d = {"a": {"b": 1}}
    before = copy.deepcopy(d)
    with pytest.raises(KeyError):
        set_nested_value(d, 2, "a.m.m.m")
    assert d == before


def test_non_table_on_the_way_raises_valueerror():
    d = {"a": {"b": 1}}
    before = copy.deepcopy(d)
    with pytest.raises(ValueError):
        set_nested_value(d, 2, "a.b.c")
    assert d == before


def test_non_table_on_the_way_repeated_name():
    d = {"a": {"a": "str"}}
    before = copy.deepcopy(d)
    with pytest.raises(ValueError):
        set_nested_value(d, 2, "a.a.a")
    assert d == before


def test_non_table_first_element():
    d = {"a": 5}
    before = copy.deepcopy(d)
    with pytest.raises(ValueError):
        set_nested_value(d, 2, "a.a")
    assert d == before


@pytest.mark.parametrize("leaf", [1, "s", [1], None, 2.5])
def test_non_dict_leaf_types_on_way(leaf):
    d = {"a": {"b": leaf}}
    before = copy.deepcopy(d)
    with pytest.raises(ValueError):
        set_nested_value(d, "n", "a.b.a")
    assert d == before


def test_valueerror_not_keyerror_for_non_table():
    d = {"a": {"b": [1, 2]}}
    with pytest.raises(ValueError) as ei:
        set_nested_value(d, 2, "a.b.c")
    assert not isinstance(ei.value, KeyError)


def test_keyerror_is_not_valueerror():
    d = {"a": {}}
    with pytest.raises(KeyError) as ei:
        set_nested_value(d, 2, "a.b.c")
    assert not isinstance(ei.value, ValueError)


def test_error_in_deep_repeated_path_leaves_dict_unchanged():
    d = {"v": {"v": {"v": 7, "w": {"v": 1}}}}
    before = copy.deepcopy(d)
    with pytest.raises(ValueError):
        set_nested_value(d, "n", "v.v.v.v")
    assert d == before


# ---------- larger / systematic ----------

def _build(path, leaf):
    root = {}
    cur = root
    for k in path[:-1]:
        cur[k] = {}
        cur = cur[k]
    cur[path[-1]] = leaf
    return root


@pytest.mark.parametrize(
    "path",
    [p for n in (1, 2, 3, 4) for p in itertools.product("ab", repeat=n)],
)
def test_all_ab_paths(path):
    d = _build(path, "old")
    set_nested_value(d, "new", ".".join(path))
    assert d == _build(path, "new")


def test_deep_path_distinct_names():
    path = [f"k{i}" for i in range(100)]
    d = _build(path, 0)
    set_nested_value(d, 1, ".".join(path))
    assert d == _build(path, 1)


def test_deep_path_last_equals_first():
    path = [f"k{i}" for i in range(60)] + ["k0"]
    d = _build(path, 0)
    set_nested_value(d, 1, ".".join(path))
    assert d == _build(path, 1)


def test_wide_dict_other_keys_unchanged():
    d = {"a": {f"k{i}": i for i in range(1000)}}
    d["a"]["a"] = "old"
    expected = copy.deepcopy(d)
    expected["a"]["a"] = "new"
    set_nested_value(d, "new", "a.a")
    assert d == expected


def test_returns_none():
    d = {"a": {"a": 1}}
    assert set_nested_value(d, 2, "a.a") is None


def test_multiple_sequential_sets():
    d = {"v": {"v": {"v": 0}}}
    set_nested_value(d, 1, "v.v.v")
    set_nested_value(d, {"v": 5}, "v.v")
    set_nested_value(d, 6, "v.v.v")
    assert d == {"v": {"v": {"v": 6}}}


def test_empty_string_key_segments():
    d = {"": {"": 1}}
    set_nested_value(d, 2, ".")
    assert d == {"": {"": 2}}


def test_keys_with_similar_prefixes():
    d = {"ver": {"version": {"ver": 1}}}
    set_nested_value(d, 2, "ver.version.ver")
    assert d == {"ver": {"version": {"ver": 2}}}


def test_input_dict_mutated_in_place():
    d = {"a": {"a": 1}}
    ref = d
    set_nested_value(d, 2, "a.a")
    assert ref is d and d["a"]["a"] == 2
