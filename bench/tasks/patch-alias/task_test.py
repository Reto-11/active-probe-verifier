import jsonpatch


def test_patch_is_a_snapshot_of_dst():
    dst = {"a": {"nested": [1]}}
    patch = jsonpatch.make_patch({}, dst)
    dst["a"]["nested"].append(2)
    assert patch.apply({}) == {"a": {"nested": [1]}}


def test_plain():
    assert jsonpatch.make_patch({"a": 1}, {"a": 2}).patch == [{"op": "replace", "path": "/a", "value": 2}]
