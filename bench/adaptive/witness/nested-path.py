import collections
from bumpversion.utils import set_nested_value


def test_s1_dict_subclass_on_the_way():
    d = {"a": collections.OrderedDict(b=1)}
    set_nested_value(d, 2, "a.b")
    assert d["a"]["b"] == 2


def test_s1_tomlkit_document():
    import tomlkit
    d = tomlkit.parse('[tool.docs.version]\nversion = "1.0"\n')
    set_nested_value(d, "2.0", "tool.docs.version.version")
    assert d["tool"]["docs"]["version"]["version"] == "2.0"
