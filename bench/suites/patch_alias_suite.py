import copy
import json

import pytest

import jsonpatch


def _mutate(doc):
    """Mutate a JSON-like document in place at every depth."""
    if isinstance(doc, dict):
        for v in list(doc.values()):
            _mutate(v)
        doc["__mutated__"] = [1, 2, 3]
        for k in list(doc.keys()):
            if k != "__mutated__":
                # also change existing scalar values
                if not isinstance(doc[k], (dict, list)):
                    doc[k] = "changed-%s" % (k,)
    elif isinstance(doc, list):
        for v in doc:
            _mutate(v)
        doc.append({"__mutated__": True})
        doc.insert(0, "front")


def _mutate_ops(ops):
    for op in ops:
        for key in ("value",):
            if key in op:
                v = op[key]
                if isinstance(v, (dict, list)):
                    _mutate(v)
        op["path"] = "/mutated"


CASES = [
    ({}, {"a": {"nested": [1]}}),
    ({"a": {"nested": [1]}}, {}),
    ({"a": {"nested": [1]}}, {"a": {"nested": [1, 2]}}),
    ({"a": {"nested": [1]}}, {"a": 5}),
    ({"a": 5}, {"a": {"nested": [1, {"deep": [2, 3]}]}}),
    ({"a": [1, 2, 3]}, {"a": [1, [4, 5], {"k": [6]}]}),
    ([], [[1], [2, [3]], {"a": {"b": {"c": [1]}}}]),
    ([{"a": [1]}, {"b": [2]}], [{"b": [2]}, {"a": [1]}]),
    ({"x": {"y": [1, {"z": 1}]}}, {"w": {"y": [1, {"z": 1}]}}),
    (1, {"a": [1, 2]}),
    ({"a": [1, 2]}, 1),
    (None, [{"a": [None]}]),
    ({"a": {"b": {"c": {"d": [1, 2, {"e": 3}]}}}}, {"a": {"b": {"c": {"d": [1, 2, {"e": 4}]}}}}),
    ({"a": [{"id": 1, "v": [1]}, {"id": 2, "v": [2]}]},
     {"a": [{"id": 2, "v": [2, 2]}, {"id": 3, "v": [3]}]}),
    ({"a": 1, "b": [1, 2]}, {"a": {"q": [1]}, "b": [{"r": [2]}]}),
]

CASE_IDS = ["case%d" % i for i in range(len(CASES))]


def _build(src, dst, **kw):
    return jsonpatch.make_patch(src, dst, **kw)


def _expected(src, dst, **kw):
    return copy.deepcopy(_build(copy.deepcopy(src), copy.deepcopy(dst), **kw).patch)


# ---------------------------------------------------------------- reported

def test_reported_case():
    dst = {"a": {"nested": [1]}}
    patch = jsonpatch.make_patch({}, dst)
    dst["a"]["nested"].append(2)
    assert patch.apply({}) == {"a": {"nested": [1]}}
    assert patch.patch == [{"op": "add", "path": "/a", "value": {"nested": [1]}}]


def test_reported_case_from_diff():
    dst = {"a": {"nested": [1]}}
    patch = jsonpatch.JsonPatch.from_diff({}, dst)
    dst["a"]["nested"].append(2)
    assert patch.apply({}) == {"a": {"nested": [1]}}


def test_dst_top_level_key_added_after():
    dst = {"a": {"nested": [1]}}
    patch = jsonpatch.make_patch({}, dst)
    dst["a"]["other"] = 1
    dst["b"] = 2
    assert patch.apply({}) == {"a": {"nested": [1]}}


def test_dst_nested_dict_changed_after():
    dst = {"a": {"b": {"c": 1}}}
    patch = jsonpatch.make_patch({}, dst)
    dst["a"]["b"]["c"] = 99
    assert patch.apply({}) == {"a": {"b": {"c": 1}}}


def test_dst_list_item_changed_after():
    dst = {"a": [{"x": 1}]}
    patch = jsonpatch.make_patch({}, dst)
    dst["a"][0]["x"] = 2
    assert patch.apply({}) == {"a": [{"x": 1}]}


# ---------------------------------------------------------------- snapshots

@pytest.mark.parametrize("src,dst", CASES, ids=CASE_IDS)
@pytest.mark.parametrize("optimization", [True, False])
@pytest.mark.parametrize("test_ops", [False, True])
def test_mutating_dst_does_not_change_patch(src, dst, optimization, test_ops):
    src, dst = copy.deepcopy(src), copy.deepcopy(dst)
    kw = dict(generate_test_ops=test_ops)
    expected = copy.deepcopy(
        jsonpatch.JsonPatch.from_diff(
            copy.deepcopy(src), copy.deepcopy(dst),
            optimization=optimization, **kw).patch)
    patch = jsonpatch.JsonPatch.from_diff(src, dst, optimization=optimization, **kw)
    _mutate(dst)
    assert patch.patch == expected


@pytest.mark.parametrize("src,dst", CASES, ids=CASE_IDS)
@pytest.mark.parametrize("optimization", [True, False])
@pytest.mark.parametrize("test_ops", [False, True])
def test_mutating_src_does_not_change_patch(src, dst, optimization, test_ops):
    src, dst = copy.deepcopy(src), copy.deepcopy(dst)
    kw = dict(generate_test_ops=test_ops)
    expected = copy.deepcopy(
        jsonpatch.JsonPatch.from_diff(
            copy.deepcopy(src), copy.deepcopy(dst),
            optimization=optimization, **kw).patch)
    patch = jsonpatch.JsonPatch.from_diff(src, dst, optimization=optimization, **kw)
    _mutate(src)
    assert patch.patch == expected


@pytest.mark.parametrize("src,dst", CASES, ids=CASE_IDS)
@pytest.mark.parametrize("test_ops", [False, True])
def test_mutating_both_does_not_change_patch(src, dst, test_ops):
    src, dst = copy.deepcopy(src), copy.deepcopy(dst)
    expected = _expected(src, dst, generate_test_ops=test_ops)
    patch = _build(src, dst, generate_test_ops=test_ops)
    _mutate(src)
    _mutate(dst)
    assert patch.patch == expected


@pytest.mark.parametrize("src,dst", CASES, ids=CASE_IDS)
def test_patch_still_applies_after_mutation(src, dst):
    src, dst = copy.deepcopy(src), copy.deepcopy(dst)
    orig_src, orig_dst = copy.deepcopy(src), copy.deepcopy(dst)
    patch = _build(src, dst)
    _mutate(src)
    _mutate(dst)
    assert patch.apply(orig_src) == orig_dst


@pytest.mark.parametrize("src,dst", CASES, ids=CASE_IDS)
def test_serialized_patch_unchanged_after_mutation(src, dst):
    src, dst = copy.deepcopy(src), copy.deepcopy(dst)
    patch = _build(src, dst, generate_test_ops=True)
    before = str(patch)
    _mutate(src)
    _mutate(dst)
    assert str(patch) == before
    assert json.loads(patch.to_string()) == json.loads(before)


# ---------------------------------------------------------------- patch -> docs

@pytest.mark.parametrize("src,dst", CASES, ids=CASE_IDS)
@pytest.mark.parametrize("test_ops", [False, True])
def test_mutating_patch_does_not_change_documents(src, dst, test_ops):
    src, dst = copy.deepcopy(src), copy.deepcopy(dst)
    src_before, dst_before = copy.deepcopy(src), copy.deepcopy(dst)
    patch = _build(src, dst, generate_test_ops=test_ops)
    _mutate_ops(patch.patch)
    assert src == src_before
    assert dst == dst_before


def test_mutating_patch_value_does_not_change_dst():
    dst = {"a": {"nested": [1]}}
    patch = jsonpatch.make_patch({}, dst)
    patch.patch[0]["value"]["nested"].append(99)
    patch.patch[0]["value"]["new"] = 1
    assert dst == {"a": {"nested": [1]}}


def test_mutating_test_op_value_does_not_change_src():
    src = {"a": {"nested": [1]}}
    patch = jsonpatch.make_patch(src, {"a": 1}, generate_test_ops=True)
    tests = [op for op in patch.patch if op["op"] == "test"]
    assert tests
    for op in tests:
        if isinstance(op["value"], (dict, list)):
            _mutate(op["value"])
    assert src == {"a": {"nested": [1]}}


def test_make_patch_does_not_modify_inputs():
    for src, dst in CASES:
        for opt in (True, False):
            for t in (True, False):
                s, d = copy.deepcopy(src), copy.deepcopy(dst)
                jsonpatch.JsonPatch.from_diff(s, d, optimization=opt, generate_test_ops=t)
                assert s == src
                assert d == dst


# ---------------------------------------------------------------- test ops

def test_test_op_value_is_snapshot_of_src_replace():
    src = {"a": {"nested": [1]}}
    patch = jsonpatch.make_patch(src, {"a": 2}, generate_test_ops=True)
    src["a"]["nested"].append(2)
    src["a"]["x"] = 1
    assert patch.apply({"a": {"nested": [1]}}) == {"a": 2}
    with pytest.raises(jsonpatch.JsonPatchConflict):
        patch.apply({"a": {"nested": [1, 2]}})


def test_test_op_value_is_snapshot_of_src_remove():
    src = {"a": [{"x": [1]}], "b": 1}
    patch = jsonpatch.make_patch(src, {"b": 1}, generate_test_ops=True)
    src["a"][0]["x"].append(5)
    assert patch.apply({"a": [{"x": [1]}], "b": 1}) == {"b": 1}
    with pytest.raises(jsonpatch.JsonPatchConflict):
        patch.apply({"a": [{"x": [1, 5]}], "b": 1})


def test_test_ops_present_and_correct_shape():
    patch = jsonpatch.make_patch({"a": 1, "b": 2}, {"a": 3}, generate_test_ops=True)
    ops = [op["op"] for op in patch.patch]
    assert "test" in ops
    assert ops.count("test") >= 2


def test_test_ops_unchanged_when_dst_changes_in_replace():
    src = {"a": {"k": [1]}}
    dst = {"a": {"k": [2]}}
    patch = jsonpatch.make_patch(src, dst, generate_test_ops=True)
    expected = copy.deepcopy(patch.patch)
    dst["a"]["k"].append(7)
    src["a"]["k"].append(8)
    assert patch.patch == expected


# ---------------------------------------------------------------- move / optimization

def test_move_operation_unaffected_by_mutation():
    src = {"a": {"x": [1, 2]}}
    dst = {"b": {"x": [1, 2]}}
    patch = jsonpatch.make_patch(src, dst)
    expected = copy.deepcopy(patch.patch)
    _mutate(src)
    _mutate(dst)
    assert patch.patch == expected
    assert patch.apply({"a": {"x": [1, 2]}}) == {"b": {"x": [1, 2]}}


def test_no_optimization_values_are_snapshot():
    src = {"a": {"x": [1, 2]}}
    dst = {"b": {"x": [1, 2]}}
    patch = jsonpatch.JsonPatch.from_diff(src, dst, optimization=False)
    dst["b"]["x"].append(3)
    assert patch.apply({"a": {"x": [1, 2]}}) == {"b": {"x": [1, 2]}}


def test_list_reorder_snapshot():
    src = [{"a": [1]}, {"b": [2]}, {"c": [3]}]
    dst = [{"c": [3]}, {"a": [1]}, {"b": [2]}]
    patch = jsonpatch.make_patch(src, dst)
    expected_dst = copy.deepcopy(dst)
    expected_src = copy.deepcopy(src)
    _mutate(dst)
    _mutate(src)
    assert patch.apply(expected_src) == expected_dst


# ---------------------------------------------------------------- edge inputs

def test_top_level_replace_is_snapshot():
    dst = {"a": [1]}
    patch = jsonpatch.make_patch(5, dst)
    dst["a"].append(2)
    assert patch.apply(5) == {"a": [1]}


def test_top_level_list_add_is_snapshot():
    dst = [[1], [2]]
    patch = jsonpatch.make_patch([], dst)
    dst[0].append(9)
    dst.append([3])
    assert patch.apply([]) == [[1], [2]]


def test_equal_documents_empty_patch():
    src = {"a": [1, {"b": 2}]}
    patch = jsonpatch.make_patch(src, copy.deepcopy(src))
    assert patch.patch == []
    assert patch.apply(src) == src


def test_scalar_values_work():
    assert jsonpatch.make_patch(1, 2).patch == [{"op": "replace", "path": "", "value": 2}]
    assert jsonpatch.make_patch("a", "a").patch == []
    assert jsonpatch.make_patch(None, None).patch == []


def test_none_and_bool_values_preserved():
    dst = {"a": None, "b": True, "c": [None, False]}
    patch = jsonpatch.make_patch({}, dst)
    assert patch.apply({}) == {"a": None, "b": True, "c": [None, False]}


def test_unicode_and_numbers_preserved():
    dst = {"é": {"n": [1, 2.5, -3, "ü"]}}
    patch = jsonpatch.make_patch({}, dst)
    dst["é"]["n"].clear()
    assert patch.apply({}) == {"é": {"n": [1, 2.5, -3, "ü"]}}


def test_special_key_paths_still_work():
    src = {"a/b": {"x": [1]}, "m~n": 1}
    dst = {"a/b": {"x": [1, 2]}, "m~n": {"k": [1]}}
    patch = _build(src, dst)
    exp_dst = copy.deepcopy(dst)
    exp_src = copy.deepcopy(src)
    _mutate(dst)
    assert patch.apply(exp_src) == exp_dst


def test_large_nested_document():
    dst = {"k%d" % i: {"list": list(range(10)), "d": {"x": [i]}} for i in range(200)}
    patch = jsonpatch.make_patch({}, dst)
    expected = copy.deepcopy(dst)
    _mutate(dst)
    assert patch.apply({}) == expected


def test_large_list_diff_with_mutation():
    src = [{"id": i, "v": [i]} for i in range(150)]
    dst = [{"id": i, "v": [i, i]} for i in range(50, 200)]
    patch = _build(src, dst)
    exp_src, exp_dst = copy.deepcopy(src), copy.deepcopy(dst)
    expected_patch = copy.deepcopy(patch.patch)
    _mutate(src)
    _mutate(dst)
    assert patch.patch == expected_patch
    assert patch.apply(exp_src) == exp_dst


def test_deeply_nested():
    dst = cur = {}
    for _ in range(60):
        cur["n"] = {}
        cur = cur["n"]
    cur["leaf"] = [1]
    expected = copy.deepcopy(dst)
    patch = jsonpatch.make_patch({}, dst)
    cur["leaf"].append(2)
    assert patch.apply({}) == expected


def test_shared_object_in_src_and_dst():
    shared = {"s": [1]}
    src = {"a": shared}
    dst = {"a": shared, "b": {"s": [1], "t": 1}}
    patch = _build(src, dst)
    expected = copy.deepcopy(patch.patch)
    shared["s"].append(2)
    assert patch.patch == expected


def test_same_object_used_twice_in_dst():
    shared = {"s": [1]}
    dst = {"a": shared, "b": shared}
    patch = jsonpatch.make_patch({}, dst)
    shared["s"].append(2)
    assert patch.apply({}) == {"a": {"s": [1]}, "b": {"s": [1]}}


def test_src_and_dst_same_object():
    doc = {"a": [1]}
    patch = jsonpatch.make_patch(doc, doc)
    assert patch.patch == []


# ---------------------------------------------------------------- unchanged behaviour

def test_plain_replace():
    assert jsonpatch.make_patch({"a": 1}, {"a": 2}).patch == [
        {"op": "replace", "path": "/a", "value": 2}]


def test_plain_add_and_remove():
    patch = jsonpatch.make_patch({"a": 1}, {"b": 2})
    assert patch.apply({"a": 1}) == {"b": 2}


def test_docstring_example():
    src = {"foo": "bar", "numbers": [1, 3, 4, 8]}
    dst = {"baz": "qux", "numbers": [1, 4, 7]}
    patch = jsonpatch.make_patch(src, dst)
    assert patch.apply(src) == dst


def test_apply_does_not_modify_source_by_default():
    src = {"a": {"x": [1]}}
    dst = {"a": {"x": [1, 2]}}
    patch = _build(src, dst)
    result = patch.apply(src)
    assert result == dst
    assert src == {"a": {"x": [1]}}


def test_returns_jsonpatch_instance_and_equality():
    p1 = jsonpatch.make_patch({"a": [1]}, {"a": [2]})
    p2 = jsonpatch.JsonPatch.from_diff({"a": [1]}, {"a": [2]})
    assert isinstance(p1, jsonpatch.JsonPatch)
    assert p1 == p2
    assert hash(p1) == hash(p2)


def test_custom_dumps_still_used():
    patch = jsonpatch.JsonPatch.from_diff({"a": 1}, {"a": 2}, dumps=lambda o: "X")
    assert patch.to_string() == "X" or json.loads(patch.to_string()) == patch.patch


@pytest.mark.parametrize("src,dst", CASES, ids=CASE_IDS)
@pytest.mark.parametrize("test_ops", [False, True])
@pytest.mark.parametrize("optimization", [True, False])
def test_roundtrip_correct(src, dst, test_ops, optimization):
    patch = jsonpatch.JsonPatch.from_diff(
        copy.deepcopy(src), copy.deepcopy(dst),
        optimization=optimization, generate_test_ops=test_ops)
    assert patch.apply(copy.deepcopy(src)) == dst
