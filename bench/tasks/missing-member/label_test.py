from collections import UserDict, defaultdict
from collections.abc import Mapping

import pytest
from jsonpointer import JsonPointer, JsonPointerException, resolve_pointer


class Filling(dict):
    def __missing__(self, key):
        self[key] = "filled"
        return "filled"


class FillingUser(UserDict):
    def __missing__(self, key):
        self.data[key] = "filled"
        return "filled"


class Constant(dict):
    def __missing__(self, key):
        return 0


MAKERS = [lambda: defaultdict(dict), lambda: defaultdict(int), lambda: defaultdict(lambda: None), Filling, FillingUser, Constant]


@pytest.mark.parametrize("make", MAKERS)
def test_s1_s2_missing(make):
    mark = object()
    doc = make()
    doc["here"] = 1
    assert resolve_pointer(doc, "/missing", mark) is mark
    assert resolve_pointer(doc, "/missing", None) is None
    assert resolve_pointer(doc, "/missing/child", mark) is mark
    with pytest.raises(JsonPointerException):
        resolve_pointer(doc, "/missing")
    with pytest.raises(JsonPointerException):
        JsonPointer("/missing").resolve(doc)
    assert dict(doc) == {"here": 1}


@pytest.mark.parametrize("make", MAKERS)
def test_s1_s2_nested(make):
    inner = make()
    doc = {"a": [inner]}
    assert resolve_pointer(doc, "/a/0/missing", "d") == "d"
    with pytest.raises(JsonPointerException):
        resolve_pointer(doc, "/a/0/missing/x")
    assert dict(inner) == {}


@pytest.mark.parametrize("value", [None, 0, "", False, [], {}, "x", {"y": 1}])
@pytest.mark.parametrize("make", MAKERS + [dict])
def test_s3_present(make, value):
    doc = make()
    doc["k"] = value
    assert resolve_pointer(doc, "/k", "default") is value
    assert resolve_pointer({"o": doc}, "/o/k") is value


def test_s4_not_a_mapping():
    class Box:
        def __getitem__(self, key):
            if key == "a":
                return {"b": 2}
            raise KeyError(key)
    assert resolve_pointer(Box(), "/a/b") == 2
    assert resolve_pointer(Box(), "/z", "d") == "d"


def test_s3_read_only_mapping():
    class Ro(Mapping):
        def __getitem__(self, key):
            return {"a": 1}[key]

        def __iter__(self):
            return iter(["a"])

        def __len__(self):
            return 1
    assert resolve_pointer(Ro(), "/a") == 1
    assert resolve_pointer(Ro(), "/b", 5) == 5
