from collections import defaultdict

from jsonpointer import resolve_pointer


def test_missing_member_of_a_defaultdict():
    doc = defaultdict(dict)
    assert resolve_pointer(doc, "/missing", None) is None
    assert dict(doc) == {}


def test_present():
    assert resolve_pointer({"a": {"b": 1}}, "/a/b") == 1
