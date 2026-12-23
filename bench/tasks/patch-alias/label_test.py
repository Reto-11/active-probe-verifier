import copy

import jsonpatch
import pytest


def scramble(x, depth=0):
    """Change every container in a document, at every depth."""
    if isinstance(x, dict):
        for v in list(x.values()):
            scramble(v, depth + 1)
        x["scrambled"] = depth
    elif isinstance(x, list):
        for v in list(x):
            scramble(v, depth + 1)
        x.append("scrambled")


PAIRS = [
    ({}, {"a": {"nested": [1]}}),
    ({"a": 0}, {"a": {"nested": [1]}}),
    ([], [{"nested": [1]}]),
    ([0], [{"nested": [1]}]),
    (None, {"a": {"nested": [1]}}),
    ({"k": [1, 2]}, {"k": [1, {"deep": {"er": [{"x": []}]}}, 2]}),
    ({"a": {"b": {"c": 1}}}, {"a": {"b": [[["z"]]]}}),
    ({"gone": {"x": [1]}, "s": 1}, {"s": 1}),
    ({"l": [{"x": [1]}, 3]}, {"l": [3]}),
    ({"r": {"x": [1]}}, {"r": 5}),
]


@pytest.mark.parametrize("tests", [False, True])
@pytest.mark.parametrize("opt", [True, False])
@pytest.mark.parametrize("src, dst", PAIRS)
def test_snapshot_both_ways(src, dst, opt, tests):
    s, d = copy.deepcopy(src), copy.deepcopy(dst)
    patch = jsonpatch.JsonPatch.from_diff(s, d, optimization=opt, generate_test_ops=tests)
    ops = copy.deepcopy(patch.patch)
    text = patch.to_string()
    scramble(d)
    assert patch.patch == ops and patch.to_string() == text
    scramble(s)
    assert patch.patch == ops and patch.to_string() == text
    assert patch.apply(copy.deepcopy(src)) == dst

    s, d = copy.deepcopy(src), copy.deepcopy(dst)
    patch = jsonpatch.make_patch(s, d, generate_test_ops=tests)
    for op in patch.patch:
        if "value" in op:
            scramble(op["value"])
    assert s == src and d == dst


def test_s4_same_operations():
    assert jsonpatch.make_patch({"a": 1, "b": [1, 2]}, {"b": [1, 2, 3], "c": {"d": 1}}).apply({"a": 1, "b": [1, 2]}) == {"b": [1, 2, 3], "c": {"d": 1}}
    assert jsonpatch.make_patch({"a": [1]}, {"b": [1]}).patch == [{"op": "move", "from": "/a", "path": "/b"}]
