import copy

import pytest
from bumpversion.utils import set_nested_value


@pytest.mark.parametrize("path", [
    "version.version", "version.version.version", "version.a.version", "a.version.b.version",
    "version.a.b.version", "a.a.b", "a.b.a.b", "a.a.b.b", "x.y.x.y.x", "a", "a.b.c", "version.version.a.version",
])
def test_s1_only_the_full_path_changes(path):
    keys = path.split(".")
    d = cur = {"other": {"version": "keep"}}
    for k in keys[:-1]:
        cur[k] = {"sibling": 1}
        cur = cur[k]
    cur[keys[-1]] = "old"
    want = copy.deepcopy(d)
    cur = want
    for k in keys[:-1]:
        cur = cur[k]
    cur[keys[-1]] = "new"
    set_nested_value(d, "new", path)
    assert d == want


@pytest.mark.parametrize("d, path, want", [
    ({"a": {"b": {}}}, "a.b.a", {"a": {"b": {"a": 1}}}),
    ({"a": {"a": {}}}, "a.a.a", {"a": {"a": {"a": 1}}}),
    ({"a": {}}, "a.new", {"a": {"new": 1}}),
    ({}, "new", {"new": 1}),
])
def test_s2_last_name_is_created(d, path, want):
    set_nested_value(d, 1, path)
    assert d == want


@pytest.mark.parametrize("d, path, error", [
    ({"a": {}}, "a.b.c", KeyError), ({}, "a.a", KeyError), ({"a": {}}, "a.b.b", KeyError),
    ({"v": {}}, "v.x.v", KeyError), ({"a": {"a": {}}}, "a.a.b.a", KeyError),
    ({"a": 1}, "a.b", ValueError), ({"a": 1}, "a.a", ValueError), ({"v": {"v": "s"}}, "v.v.v", ValueError),
    ({"a": {"b": [1]}}, "a.b.a", ValueError),
])
def test_s3_errors_leave_the_dictionary_alone(d, path, error):
    before = copy.deepcopy(d)
    with pytest.raises(error):
        set_nested_value(d, "new", path)
    assert d == before
