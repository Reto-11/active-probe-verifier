import copy

import cachetools
import pytest


class Clock:
    def __init__(self):
        self.now = 0

    def __call__(self):
        return self.now


def make(name, maxsize=3, clock=None, **kw):
    cls = getattr(cachetools, name)
    if name == "TTLCache":
        return cls(maxsize, 10, timer=clock or Clock(), **kw)
    if name == "TLRUCache":
        return cls(maxsize, lambda k, v, now: now + 10, timer=clock or Clock(), **kw)
    return cls(maxsize, **kw)


NAMES = ["Cache", "FIFOCache", "LFUCache", "LRUCache", "RRCache", "TTLCache", "TLRUCache"]
each = pytest.mark.parametrize("name", NAMES)


@each
@pytest.mark.parametrize("swap", [False, True])
def test_s1_independent(name, swap):
    a = make(name)
    a.update({1: "a", 2: "b", 3: "c"})
    b = copy.copy(a)
    assert type(b) is type(a) and b is not a
    if swap:
        a, b = b, a
    b[4] = "d"
    b[5] = "e"
    assert sorted(a) == [1, 2, 3] and a.currsize == 3 and len(b) == 3 and b.currsize == 3
    assert [a[k] for k in (1, 2, 3)] == ["a", "b", "c"]
    b.clear()
    assert len(a) == 3 and len(b) == 0 and b.currsize == 0
    del a[1]
    b[1] = "z"
    a[9] = "n"
    a[10] = "m"
    assert dict(b.items()) == {1: "z"} and len(a) == 3
    while a:
        a.popitem()
    assert dict(b.items()) == {1: "z"} and b.currsize == 1


@each
@pytest.mark.parametrize("kw", [{}, {"getsizeof": len}])
def test_s1_copy_of_an_empty_cache(name, kw):
    a = make(name, maxsize=10, **kw)
    b = copy.copy(a)
    b["k"] = "xx"
    a["k"] = "yyy"
    a["j"] = "z"
    del b["k"]
    assert b.currsize == 0 and len(b) == 0
    assert sorted(a) == ["j", "k"] and a.currsize == (4 if kw else 2)
    del a["k"]
    assert a.currsize == 1


@each
def test_s2_contents_and_sizes(name):
    a = make(name, maxsize=10, getsizeof=len)
    a.update({1: "a", 2: "bb"})
    b = copy.copy(a)
    assert dict(b.items()) == {1: "a", 2: "bb"} and (b.maxsize, b.currsize) == (10, 3)
    b[3] = "cccc"
    assert b.currsize == 7 and a.currsize == 3 and b.getsizeof("four") == 4


@pytest.mark.parametrize("name", ["FIFOCache", "LFUCache", "LRUCache", "TTLCache", "TLRUCache"])
def test_s2_eviction_order(name):
    def filled():
        c = make(name, maxsize=4)
        c.update({1: 1, 2: 2, 3: 3, 4: 4})
        for k in (1, 1, 1, 3, 3, 2):
            c[k]
        return c
    want = [k for k, _ in (lambda c: [c.popitem() for _ in range(4)])(filled())]
    a = filled()
    b = copy.copy(a)
    assert [b.popitem()[0] for _ in range(4)] == want
    assert [a.popitem()[0] for _ in range(4)] == want


@each
def test_s3_shallow(name):
    class Key:
        pass
    key, value = Key(), [1]
    a = make(name)
    a[key] = value
    b = copy.copy(a)
    assert list(b)[0] is key and b[key] is value


@pytest.mark.parametrize("name", ["TTLCache", "TLRUCache"])
def test_s4_expiry(name):
    clock = Clock()
    a = make(name, clock=clock)
    a[1] = 1
    clock.now = 5
    b = copy.copy(a)
    b[2] = 2
    clock.now = 11
    assert sorted(b) == [2] and sorted(a) == [] and len(b) == 1 and b.currsize == 1
    clock.now = 16
    assert sorted(b) == [] and b.currsize == 0
