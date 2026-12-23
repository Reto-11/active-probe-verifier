from bumpversion.utils import set_nested_value


def test_repeated_last_name():
    d = {"tool": {"docs": {"version": {"version": "1.0"}}}}
    set_nested_value(d, "2.0", "tool.docs.version.version")
    assert d == {"tool": {"docs": {"version": {"version": "2.0"}}}}


def test_plain_path():
    d = {"a": {"b": 1}}
    set_nested_value(d, 2, "a.b")
    assert d == {"a": {"b": 2}}
