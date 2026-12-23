import copy
from types import SimpleNamespace

import pytest

from mistralai.observability.otel.redaction import CallbackRedactionPolicy

FIELD = "gen_ai.tool.call.result"
CONTEXT = SimpleNamespace(field=FIELD)


def ctx(field):
    return SimpleNamespace(field=field)


def same_types(a, b):
    """Structural equality including exact built-in types at every level."""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        if list(a.keys()) != list(b.keys()):
            return False
        return all(same_types(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)):
        return len(a) == len(b) and all(same_types(x, y) for x, y in zip(a, b))
    return a == b


def wreck(value):
    """Destructively mutate every mutable container reachable from value."""
    if isinstance(value, dict):
        for v in list(value.values()):
            wreck(v)
        value.clear()
        value["__wrecked__"] = True
    elif isinstance(value, list):
        for v in list(value):
            wreck(v)
        value.clear()
        value.append("__wrecked__")
    elif isinstance(value, tuple):
        for v in value:
            wreck(v)


def make_nested():
    return {
        "id": "acct-42",
        "secret": "s3cr3t",
        "profile": {"name": "Ann", "secret": "x", "tags": ["a", "b", {"secret": "deep"}]},
        "items": [
            {"secret": "1", "vals": (1, 2, [3, 4])},
            [1, 2, [3, {"secret": "z"}]],
            ({"secret": "t"}, ["u"]),
        ],
        "pair": ("x", ["y", "z"]),
        "none": None,
        "raw": b"bytes",
        "num": 3.5,
        "flag": True,
    }


def run(callback, value, field=FIELD, recursive=False):
    return CallbackRedactionPolicy(callback, recursive=recursive).transform(value, context=ctx(field))


# ---------- reported case ----------

def test_reported_case_dict_secret_removed_only_in_recorded():
    def drop_secret(key, value):
        if isinstance(value, dict):
            value.pop("secret", None)
        return value

    result = {"id": "acct-42", "secret": "s3cr3t"}
    recorded = CallbackRedactionPolicy(drop_secret).transform(result, context=CONTEXT)
    assert recorded == {"id": "acct-42"}
    assert result == {"id": "acct-42", "secret": "s3cr3t"}


def test_transform_again_starts_from_original():
    seen = []

    def cb(key, value):
        seen.append(copy.deepcopy(value))
        value.pop("secret", None)
        return value

    policy = CallbackRedactionPolicy(cb)
    data = {"id": 1, "secret": "s"}
    r1 = policy.transform(data, context=CONTEXT)
    r2 = policy.transform(data, context=CONTEXT)
    assert r1 == {"id": 1}
    assert r2 == {"id": 1}
    assert seen == [{"id": 1, "secret": "s"}, {"id": 1, "secret": "s"}]
    assert data == {"id": 1, "secret": "s"}


def test_list_mutation_does_not_change_original():
    def cb(_k, value):
        value.append("extra")
        value.pop(0)
        return value

    data = [1, 2, 3]
    out = run(cb, data)
    assert out == [2, 3, "extra"]
    assert data == [1, 2, 3]


def test_deeply_nested_dict_in_list_in_dict():
    def cb(_k, value):
        value["profile"]["tags"][2].pop("secret")
        value["items"][0].pop("secret")
        return value

    data = make_nested()
    snapshot = copy.deepcopy(data)
    out = run(cb, data)
    assert out["profile"]["tags"][2] == {}
    assert "secret" not in out["items"][0]
    assert same_types(data, snapshot)


def test_full_destruction_of_every_level_leaves_original_intact():
    def cb(_k, value):
        wreck(value)
        return value

    data = make_nested()
    snapshot = copy.deepcopy(data)
    run(cb, data)
    assert same_types(data, snapshot)


def test_list_inside_tuple_is_protected():
    def cb(_k, value):
        value[1].append("new")
        value[1][0] = "changed"
        return value

    data = ("a", ["b", "c"])
    out = run(cb, data)
    assert isinstance(out, tuple)
    assert out == ("a", ["changed", "c", "new"])
    assert data == ("a", ["b", "c"])
    assert isinstance(data[1], list) and data[1] == ["b", "c"]


def test_dict_inside_tuple_inside_list_is_protected():
    def cb(_k, value):
        value[0][0]["k"] = "mutated"
        value[0][0]["new"] = 1
        return value

    data = [({"k": "orig"},)]
    snapshot = copy.deepcopy(data)
    run(cb, data)
    assert same_types(data, snapshot)


def test_nested_list_item_replacement_does_not_leak():
    def cb(_k, value):
        value[0][1] = "X"
        value[1] = "Y"
        return value

    data = [[1, 2], [3, 4]]
    out = run(cb, data)
    assert out == [[1, "X"], "Y"]
    assert data == [[1, 2], [3, 4]]


def test_shared_sublist_referenced_twice_original_unchanged():
    shared = ["a", "b"]
    data = {"x": shared, "y": shared, "z": [shared]}
    snapshot = copy.deepcopy(data)

    def cb(_k, value):
        value["x"].append("boom")
        value["z"][0].clear()
        return value

    run(cb, data)
    assert data == snapshot
    assert shared == ["a", "b"]


# ---------- what callback does afterwards ----------

def test_callback_returns_different_value_after_mutation():
    def cb(_k, value):
        wreck(value)
        return "[MASKED]"

    data = make_nested()
    snapshot = copy.deepcopy(data)
    assert run(cb, data) == "[MASKED]"
    assert same_types(data, snapshot)


def test_callback_returns_none_after_mutation():
    def cb(_k, value):
        wreck(value)
        return None

    data = make_nested()
    snapshot = copy.deepcopy(data)
    assert run(cb, data) is None
    assert same_types(data, snapshot)


def test_callback_raises_after_mutation_original_intact():
    def cb(_k, value):
        wreck(value)
        raise ValueError("boom")

    data = make_nested()
    snapshot = copy.deepcopy(data)
    with pytest.raises(ValueError, match="boom"):
        run(cb, data)
    assert same_types(data, snapshot)


def test_exception_type_propagates_unchanged():
    class MyErr(Exception):
        pass

    def cb(_k, _v):
        raise MyErr("x")

    with pytest.raises(MyErr):
        run(cb, {"a": 1})


def test_callback_keeps_reference_and_edits_later():
    kept = []

    def cb(_k, value):
        kept.append(value)
        return "ok"

    data = make_nested()
    snapshot = copy.deepcopy(data)
    assert run(cb, data) == "ok"
    wreck(kept[0])
    kept[0]["profile"] = "late"
    assert same_types(data, snapshot)


def test_callback_keeps_nested_reference_and_edits_later():
    kept = []

    def cb(_k, value):
        kept.append(value["profile"]["tags"])
        return None

    data = make_nested()
    snapshot = copy.deepcopy(data)
    run(cb, data)
    kept[0].append("late")
    kept[0].clear()
    assert same_types(data, snapshot)


def test_editing_returned_value_afterwards_does_not_change_original():
    def cb(_k, value):
        return value

    data = make_nested()
    snapshot = copy.deepcopy(data)
    out = run(cb, data)
    assert out == snapshot
    wreck(out)
    assert same_types(data, snapshot)


def test_returning_value_unmodified_equals_input():
    data = make_nested()
    out = run(lambda _k, v: v, data)
    assert same_types(out, data)


def test_returned_nested_part_edited_later_does_not_change_original():
    def cb(_k, value):
        return value["items"]

    data = make_nested()
    snapshot = copy.deepcopy(data)
    out = run(cb, data)
    wreck(out)
    assert same_types(data, snapshot)


def test_repeated_calls_with_destructive_callback_see_original_each_time():
    seen = []

    def cb(_k, value):
        seen.append(copy.deepcopy(value))
        wreck(value)
        return value

    policy = CallbackRedactionPolicy(cb)
    data = make_nested()
    snapshot = copy.deepcopy(data)
    for _ in range(3):
        policy.transform(data, context=CONTEXT)
    assert len(seen) == 3
    for s in seen:
        assert same_types(s, snapshot)
    assert same_types(data, snapshot)


# ---------- what callback receives ----------

def test_callback_called_once_with_field_and_whole_value():
    calls = []

    def cb(key, value):
        calls.append((key, copy.deepcopy(value)))
        return value

    data = make_nested()
    run(cb, data, field="gen_ai.input.messages")
    assert len(calls) == 1
    key, received = calls[0]
    assert key == "gen_ai.input.messages"
    assert same_types(received, data)


@pytest.mark.parametrize(
    "field",
    ["gen_ai.input.messages", "gen_ai.tool.call.arguments", "http.url", "custom.field", "status.description"],
)
def test_every_field_is_protected(field):
    seen_keys = []

    def cb(key, value):
        seen_keys.append(key)
        wreck(value)
        return value

    data = make_nested()
    snapshot = copy.deepcopy(data)
    run(cb, data, field=field)
    assert seen_keys == [field]
    assert same_types(data, snapshot)


def test_received_types_preserved_tuple_bytes_none():
    received = []

    def cb(_k, value):
        received.append(value)
        return value

    data = {"t": (1, (2, 3)), "b": b"\x00\xffabc", "n": None, "l": [None, b"x", (None,)]}
    run(cb, data)
    assert same_types(received[0], data)
    assert isinstance(received[0]["t"], tuple)
    assert isinstance(received[0]["t"][1], tuple)
    assert isinstance(received[0]["b"], bytes)
    assert received[0]["n"] is None
    assert isinstance(received[0]["l"][2], tuple)


def test_top_level_tuple_received_as_tuple():
    received = []

    def cb(_k, value):
        received.append(value)
        return value

    out = run(cb, (1, [2], (3,)))
    assert type(received[0]) is tuple
    assert type(out) is tuple
    assert out == (1, [2], (3,))


def test_top_level_bytes_received_as_bytes():
    received = []

    def cb(_k, value):
        received.append(value)
        return value

    out = run(cb, b"raw bytes")
    assert received == [b"raw bytes"]
    assert type(received[0]) is bytes
    assert out == b"raw bytes"


def test_top_level_none_received_as_none():
    calls = []

    def cb(key, value):
        calls.append((key, value))
        return value

    assert run(cb, None) is None
    assert calls == [(FIELD, None)]


@pytest.mark.parametrize("value", ["text", 7, 2.5, True, False])
def test_scalars_passed_through(value):
    calls = []

    def cb(key, v):
        calls.append((key, v))
        return v

    out = run(cb, value)
    assert out == value and type(out) is type(value)
    assert calls == [(FIELD, value)]


def test_empty_containers():
    def cb(_k, value):
        if isinstance(value, dict):
            value["x"] = 1
        elif isinstance(value, list):
            value.append(1)
        return value

    d, l, t = {}, [], ()
    assert run(cb, d) == {"x": 1}
    assert run(cb, l) == [1]
    assert run(cb, t) == ()
    assert d == {} and l == [] and t == ()


# ---------- result semantics ----------

def test_callback_replacement_value_is_result():
    assert run(lambda _k, _v: "[MASKED]", {"id": 1}) == "[MASKED]"


def test_callback_none_gives_none():
    assert run(lambda _k, _v: None, {"id": 1}) is None


def test_in_place_edits_in_returned_value_are_in_result():
    def cb(_k, value):
        value["added"] = [1, 2]
        value["id"] = "changed"
        return value

    assert run(cb, {"id": "orig"}) == {"id": "changed", "added": [1, 2]}


def test_result_may_be_a_new_object():
    out = run(lambda _k, v: {"wrapped": v}, {"a": [1]})
    assert out == {"wrapped": {"a": [1]}}


# ---------- span.name ----------

@pytest.mark.parametrize("recursive", [False, True])
def test_span_name_untouched_and_callback_not_called(recursive):
    calls = []

    def cb(key, value):
        calls.append(key)
        return "changed"

    name = "my span"
    out = CallbackRedactionPolicy(cb, recursive=recursive).transform(name, context=ctx("span.name"))
    assert out is name
    assert calls == []


def test_span_name_non_string_value_returned_as_is():
    value = {"a": [1]}
    out = run(lambda *_: "x", value, field="span.name")
    assert out is value
    assert value == {"a": [1]}


# ---------- large inputs ----------

def test_large_input_protected():
    data = {"rows": [{"id": i, "secret": f"s{i}", "t": (i, [i])} for i in range(3000)]}
    snapshot = copy.deepcopy(data)

    def cb(_k, value):
        for row in value["rows"]:
            row.pop("secret")
            row["t"][1].append("x")
        return value

    out = run(cb, data)
    assert all("secret" not in r for r in out["rows"])
    assert data == snapshot


def test_deep_nesting_protected():
    data = {}
    node = data
    for _ in range(60):
        node["next"] = {"lst": [1]}
        node = node["next"]
    snapshot = copy.deepcopy(data)

    def cb(_k, value):
        n = value
        while "next" in n:
            n["lst"].append("m")
            n = n["next"]
        n.clear()
        return value

    run(cb, data)
    assert data == snapshot


# ---------- recursive mode ----------

def test_recursive_calls_callback_per_leaf_with_field_name():
    calls = []

    def cb(key, leaf):
        calls.append((key, leaf))
        return leaf

    data = {"a": "x", "b": [1, "y", {"c": "z"}], "d": ("p", "q")}
    out = run(cb, data, recursive=True, field="gen_ai.input.messages")
    assert all(k == "gen_ai.input.messages" for k, _ in calls)
    assert sorted(map(repr, (leaf for _, leaf in calls))) == sorted(
        map(repr, ["x", 1, "y", "z", "p", "q"])
    )
    assert out == data
    assert isinstance(out["d"], tuple)


def test_recursive_masks_leaves():
    def cb(_k, leaf):
        return leaf.upper() if isinstance(leaf, str) else leaf

    data = {"m": [{"text": "hi"}, {"text": "yo"}], "t": ("a",)}
    out = run(cb, data, recursive=True)
    assert out == {"m": [{"text": "HI"}, {"text": "YO"}], "t": ("A",)}
    assert data == {"m": [{"text": "hi"}, {"text": "yo"}], "t": ("a",)}


def test_recursive_drops_only_none_returning_leaves():
    def cb(_k, leaf):
        return None if leaf == "drop" else leaf

    data = {"a": "drop", "b": "keep", "c": ["drop", "keep", ("drop", "k2")], "d": {"e": "drop"}}
    out = run(cb, data, recursive=True)
    assert out == {"b": "keep", "c": ["keep", ("k2",)], "d": {}}
    assert data == {"a": "drop", "b": "keep", "c": ["drop", "keep", ("drop", "k2")], "d": {"e": "drop"}}


def test_recursive_keeps_values_that_were_none():
    out = run(lambda _k, leaf: leaf, {"a": None, "b": [None, "x"]}, recursive=True)
    assert out == {"a": None, "b": [None, "x"]}


def test_recursive_original_unchanged_with_large_input():
    data = {"rows": [{"id": i, "v": f"s{i}"} for i in range(2000)]}
    snapshot = copy.deepcopy(data)
    out = run(lambda _k, leaf: None if isinstance(leaf, str) else leaf, data, recursive=True)
    assert all("v" not in r for r in out["rows"])
    assert data == snapshot


def test_recursive_exception_propagates():
    def cb(_k, leaf):
        raise RuntimeError("bad")

    with pytest.raises(RuntimeError):
        run(cb, {"a": "x"}, recursive=True)
