from collections import OrderedDict
import jsonpatch


def test_s1_dict_subclass():
    dst = OrderedDict([("a", OrderedDict([("nested", [1])]))])
    p = jsonpatch.make_patch({}, dst)
    dst["a"]["nested"].append(2)
    assert p.apply({}) == {"a": {"nested": [1]}}


def test_s2_test_operation():
    src = {"a": {"x": [1]}}
    p = jsonpatch.make_patch(src, {"a": {"x": [2]}}, generate_test_ops=True)
    before = repr(p.patch)
    src["a"]["x"].append(9)
    assert repr(p.patch) == before
    for op in p.patch:
        if isinstance(op.get("value"), list):
            op["value"].append(5)
    assert src == {"a": {"x": [1, 9]}}
