import copy
import pickle

import pytest

import cachetools


class FakeTimer:
    def __init__(self, t=0.0):
        self.t = t

    def __call__(self):
        return self.t

    def tick(self, d=1):
        self.t += d


def make(cls, maxsize=4, getsizeof=None, timer=None):
    if cls is cachetools.Cache:
        return cls(maxsize, getsizeof=getsizeof)
    if cls in (cachetools.FIFOCache, cachetools.LFUCache, cachetools.LRUCache):
        return cls(maxsize, getsizeof=getsizeof)
    if cls is cachetools.RRCache:
        return cls(maxsize, getsizeof=getsizeof)
    if cls is cachetools.TTLCache:
        return cls(maxsize, ttl=100, timer=timer or FakeTimer(), getsizeof=getsizeof)
    if cls is cachetools.TLRUCache:
        return cls(maxsize, ttu=lambda k, v, t: t + 100,
                   timer=timer or FakeTimer(), getsizeof=getsizeof)
    raise AssertionError(cls)


ALL = [
    cachetools.Cache,
    cachetools.FIFOCache,
    cachetools.LFUCache,
    cachetools.LRUCache,
    cachetools.RRCache,
    cachetools.TTLCache,
    cachetools.TLRUCache,
]
ORDERED = [
    cachetools.FIFOCache,
    cachetools.LFUCache,
    cachetools.LRUCache,
    cachetools.TTLCache,
    cachetools.TLRUCache,
]


def items(c):
    return {k: c[k] for k in list(c)}


@pytest.fixture(params=ALL, ids=lambda c: c.__name__)
def cls(request):
    return request.param


# ---------- reported case ----------

def test_reported_lru_case():
    cache = cachetools.LRUCache(maxsize=2)
    cache.update({1: 1, 2: 2})
    other = copy.copy(cache)
    other[3] = 3
    assert sorted(cache) == [1, 2]
    assert cache.currsize == 2
    assert len(cache) == 2
    assert len(other) == 2 and other[3] == 3
    assert other.currsize == 2


def test_copy_same_contents(cls):
    c = make(cls)
    c.update({1: "a", 2: "b", 3: "c"})
    o = copy.copy(c)
    assert type(o) is type(c)
    assert o is not c
    assert items(o) == {1: "a", 2: "b", 3: "c"}
    assert len(o) == 3
    assert o.currsize == c.currsize == 3
    assert o.maxsize == c.maxsize == 4


def test_add_to_copy_does_not_affect_original(cls):
    c = make(cls, maxsize=10)
    c.update({1: 1, 2: 2})
    o = copy.copy(c)
    o[3] = 3
    assert 3 not in c
    assert len(c) == 2 and c.currsize == 2
    assert items(c) == {1: 1, 2: 2}
    assert len(o) == 3 and o.currsize == 3


def test_add_to_original_does_not_affect_copy(cls):
    c = make(cls, maxsize=10)
    c.update({1: 1, 2: 2})
    o = copy.copy(c)
    c[3] = 3
    c[4] = 4
    assert items(o) == {1: 1, 2: 2}
    assert o.currsize == 2


def test_overwrite_in_copy_independent(cls):
    c = make(cls, maxsize=10)
    c.update({1: "x", 2: "y"})
    o = copy.copy(c)
    o[1] = "changed"
    assert c[1] == "x"
    assert o[1] == "changed"


def test_delete_from_copy_independent(cls):
    c = make(cls, maxsize=10)
    c.update({1: 1, 2: 2, 3: 3})
    o = copy.copy(c)
    del o[2]
    assert 2 in c and len(c) == 3 and c.currsize == 3
    assert 2 not in o and len(o) == 2 and o.currsize == 2


def test_delete_from_original_independent(cls):
    c = make(cls, maxsize=10)
    c.update({1: 1, 2: 2, 3: 3})
    o = copy.copy(c)
    del c[1]
    c.pop(2)
    assert items(o) == {1: 1, 2: 2, 3: 3}
    assert o.currsize == 3


def test_clear_copy_independent(cls):
    c = make(cls, maxsize=10)
    c.update({1: 1, 2: 2, 3: 3})
    o = copy.copy(c)
    o.clear()
    assert len(o) == 0 and o.currsize == 0
    assert items(c) == {1: 1, 2: 2, 3: 3}
    assert c.currsize == 3


def test_clear_original_independent(cls):
    c = make(cls, maxsize=10)
    c.update({1: 1, 2: 2, 3: 3})
    o = copy.copy(c)
    c.clear()
    assert len(c) == 0
    assert items(o) == {1: 1, 2: 2, 3: 3}
    assert o.currsize == 3


def test_popitem_copy_independent(cls):
    c = make(cls, maxsize=10)
    c.update({1: 1, 2: 2, 3: 3})
    o = copy.copy(c)
    k, v = o.popitem()
    assert k not in o
    assert len(o) == 2
    assert k in c and len(c) == 3 and c.currsize == 3


def test_eviction_in_copy_keeps_original_intact(cls):
    c = make(cls, maxsize=3)
    c.update({1: 1, 2: 2, 3: 3})
    o = copy.copy(c)
    for i in range(10, 20):
        o[i] = i
    assert items(c) == {1: 1, 2: 2, 3: 3}
    assert c.currsize == 3
    assert len(o) == 3 and o.currsize == 3


def test_eviction_in_original_keeps_copy_intact(cls):
    c = make(cls, maxsize=3)
    c.update({1: 1, 2: 2, 3: 3})
    o = copy.copy(c)
    for i in range(10, 20):
        c[i] = i
    assert items(o) == {1: 1, 2: 2, 3: 3}
    assert o.currsize == 3
    assert len(c) == 3


def test_empty_cache_copy(cls):
    c = make(cls)
    o = copy.copy(c)
    assert len(o) == 0 and o.currsize == 0
    o[1] = 1
    assert len(c) == 0 and c.currsize == 0
    assert 1 not in c
    c[2] = 2
    assert 2 not in o


def test_full_cache_copy_then_fill_both(cls):
    c = make(cls, maxsize=2)
    c.update({1: 1, 2: 2})
    o = copy.copy(c)
    o[3] = 3
    c[4] = 4
    assert len(c) == 2 and len(o) == 2
    assert 4 in c and 4 not in o
    assert 3 in o and 3 not in c
    assert c.currsize == 2 and o.currsize == 2


# ---------- sizes ----------

@pytest.mark.parametrize("cls", ALL, ids=lambda c: c.__name__)
def test_getsizeof_copy_preserved(cls):
    c = make(cls, maxsize=10, getsizeof=len)
    c["a"] = "xxx"
    c["b"] = "yy"
    o = copy.copy(c)
    assert o.currsize == 5
    assert o.maxsize == 10
    assert o.getsizeof("abcd") == 4
    o["c"] = "zzzzz"
    assert o.currsize == 10
    assert c.currsize == 5
    assert "c" not in c
    assert items(c) == {"a": "xxx", "b": "yy"}


@pytest.mark.parametrize("cls", ALL, ids=lambda c: c.__name__)
def test_getsizeof_overwrite_and_delete_in_copy(cls):
    c = make(cls, maxsize=20, getsizeof=len)
    c["a"] = "xxx"
    c["b"] = "yy"
    o = copy.copy(c)
    o["a"] = "x"
    assert o.currsize == 3
    assert c.currsize == 5
    del o["b"]
    assert o.currsize == 1
    assert c.currsize == 5
    assert c["b"] == "yy"
    del c["a"]
    assert c.currsize == 2
    assert o.currsize == 1


@pytest.mark.parametrize("cls", ALL, ids=lambda c: c.__name__)
def test_too_large_value_still_rejected_in_copy(cls):
    c = make(cls, maxsize=3, getsizeof=len)
    c["a"] = "x"
    o = copy.copy(c)
    with pytest.raises(ValueError):
        o["b"] = "toolong"
    assert items(o) == {"a": "x"}
    assert o.currsize == 1


def test_maxsize_zero_copy():
    c = cachetools.Cache(maxsize=0)
    o = copy.copy(c)
    with pytest.raises(ValueError):
        o[1] = 1
    assert len(o) == 0


# ---------- eviction state ----------

def test_fifo_order_preserved():
    c = cachetools.FIFOCache(3)
    c.update({1: 1, 2: 2, 3: 3})
    o = copy.copy(c)
    assert list(o) == list(c)
    o[4] = 4
    assert 1 not in o and set(o) == {2, 3, 4}
    assert set(c) == {1, 2, 3}
    c[5] = 5
    assert 1 not in c and set(c) == {2, 3, 5}
    assert set(o) == {2, 3, 4}


def test_fifo_copy_popitem_order():
    c = cachetools.FIFOCache(5)
    c.update({1: 1, 2: 2, 3: 3})
    o = copy.copy(c)
    assert o.popitem() == (1, 1)
    assert o.popitem() == (2, 2)
    assert c.popitem() == (1, 1)
    assert c.popitem() == (2, 2)
    assert c.popitem() == (3, 3)
    assert o.popitem() == (3, 3)


def test_lru_order_preserved_and_independent():
    c = cachetools.LRUCache(3)
    c.update({1: 1, 2: 2, 3: 3})
    c[1]  # order now 2, 3, 1
    o = copy.copy(c)
    o[4] = 4  # evicts 2
    assert set(o) == {1, 3, 4}
    assert set(c) == {1, 2, 3}
    c[5] = 5  # evicts 2 from c as well, independent of o
    assert set(c) == {1, 3, 5}
    assert set(o) == {1, 3, 4}


def test_lru_access_in_copy_does_not_reorder_original():
    c = cachetools.LRUCache(3)
    c.update({1: 1, 2: 2, 3: 3})
    o = copy.copy(c)
    o[1]  # in o, 1 is most recent
    o[4] = 4  # evicts 2 in o
    assert set(o) == {1, 3, 4}
    c[4] = 4  # in c, 1 is still the oldest
    assert set(c) == {2, 3, 4}


def test_lru_access_in_original_does_not_reorder_copy():
    c = cachetools.LRUCache(3)
    c.update({1: 1, 2: 2, 3: 3})
    o = copy.copy(c)
    c[1]
    c[2]
    o[4] = 4  # 1 is least recently used in o
    assert set(o) == {2, 3, 4}


def test_lfu_counts_preserved_and_independent():
    c = cachetools.LFUCache(3)
    c.update({1: 1, 2: 2, 3: 3})
    c[1]
    c[1]
    c[2]
    o = copy.copy(c)
    o[4] = 4  # evicts 3 (least frequent)
    assert set(o) == {1, 2, 4}
    assert set(c) == {1, 2, 3}
    # accesses in the copy do not alter the original's counts
    o[4]
    o[4]
    o[4]
    c[4] = 4  # evicts 3 from c
    assert set(c) == {1, 2, 4}
    c[5] = 5  # 4 has lowest count (1) -> evicted
    assert set(c) == {1, 2, 5}


def test_lfu_popitem_independent():
    c = cachetools.LFUCache(5)
    c.update({1: 1, 2: 2, 3: 3})
    c[2]
    c[3]
    c[3]
    o = copy.copy(c)
    assert o.popitem() == (1, 1)
    assert o.popitem() == (2, 2)
    assert c.popitem() == (1, 1)
    assert c.popitem() == (2, 2)
    assert c.popitem() == (3, 3)
    assert o.popitem() == (3, 3)
    with pytest.raises(KeyError):
        o.popitem()


def test_lfu_delete_in_copy_then_use_original():
    c = cachetools.LFUCache(4)
    c.update({1: 1, 2: 2, 3: 3})
    c[1]
    o = copy.copy(c)
    del o[1]
    del o[2]
    assert c[1] == 1 and c[2] == 2
    c[4] = 4
    c[5] = 5
    assert len(c) == 4
    assert len(o) == 1 and o[3] == 3


def test_rr_copy_independent_eviction():
    c = cachetools.RRCache(3)
    c.update({1: 1, 2: 2, 3: 3})
    o = copy.copy(c)
    for i in range(10, 40):
        o[i] = i
        assert len(o) == 3
        assert set(c) == {1, 2, 3}
    for i in range(50, 80):
        c[i] = i
        assert len(c) == 3
    assert len(o) == 3 and o.currsize == 3
    assert all(o[k] == k for k in o)
    assert all(c[k] == k for k in c)


def test_rr_choice_preserved():
    choice = lambda seq: seq[0]
    c = cachetools.RRCache(2, choice=choice)
    c.update({1: 1, 2: 2})
    o = copy.copy(c)
    assert o.choice is choice
    o[3] = 3
    assert 3 in o and len(o) == 2
    assert set(c) == {1, 2}


def test_rr_delete_in_copy_then_popitem_original():
    c = cachetools.RRCache(5)
    c.update({i: i for i in range(5)})
    o = copy.copy(c)
    for i in range(5):
        del o[i]
    assert len(o) == 0
    seen = set()
    for _ in range(5):
        k, v = c.popitem()
        assert k == v
        seen.add(k)
    assert seen == set(range(5))
    assert len(c) == 0


# ---------- timed caches ----------

@pytest.mark.parametrize("cls", [cachetools.TTLCache, cachetools.TLRUCache],
                         ids=lambda c: c.__name__)
def test_timed_copy_expiry_independent(cls):
    timer = FakeTimer()
    c = make(cls, maxsize=5, timer=timer)
    c[1] = 1
    timer.tick(50)
    c[2] = 2
    o = copy.copy(c)
    assert items(o) == {1: 1, 2: 2}
    timer.tick(60)  # 1 expired (t=110 > 100), 2 not (expires 150)
    assert 1 not in c and 2 in c
    assert 1 not in o and 2 in o
    timer.tick(100)
    assert len(c) == 0 and len(o) == 0


@pytest.mark.parametrize("cls", [cachetools.TTLCache, cachetools.TLRUCache],
                         ids=lambda c: c.__name__)
def test_timed_copy_modifications_independent(cls):
    timer = FakeTimer()
    c = make(cls, maxsize=3, timer=timer)
    c.update({1: 1, 2: 2})
    o = copy.copy(c)
    o[3] = 3
    o[4] = 4
    assert set(o) == {2, 3, 4}
    assert set(c) == {1, 2}
    assert c.currsize == 2
    del c[1]
    assert 1 in o or 1 not in o  # no crash
    assert set(c) == {2}
    assert len(o) == 3


@pytest.mark.parametrize("cls", [cachetools.TTLCache, cachetools.TLRUCache],
                         ids=lambda c: c.__name__)
def test_timed_expire_in_copy_does_not_remove_from_original(cls):
    timer = FakeTimer()
    c = make(cls, maxsize=5, timer=timer)
    c.update({1: 1, 2: 2})
    o = copy.copy(c)
    timer.tick(500)
    expired = dict(o.expire())
    assert expired == {1: 1, 2: 2}
    assert len(o) == 0
    # original handled by its own state; also expired by time but independently
    assert dict(c.expire()) == {1: 1, 2: 2}
    assert len(c) == 0


def test_ttl_copy_attributes():
    timer = FakeTimer()
    c = cachetools.TTLCache(5, ttl=42, timer=timer)
    c[1] = 1
    o = copy.copy(c)
    assert o.ttl == 42
    assert o.timer is not None
    o[2] = 2
    assert 2 not in c


def test_ttl_copy_eviction_order_independent():
    timer = FakeTimer()
    c = cachetools.TTLCache(3, ttl=100, timer=timer)
    c[1] = 1
    timer.tick(1)
    c[2] = 2
    timer.tick(1)
    c[3] = 3
    o = copy.copy(c)
    o[4] = 4
    assert set(o) == {2, 3, 4}
    assert set(c) == {1, 2, 3}
    c[5] = 5
    assert set(c) == {2, 3, 5}
    assert set(o) == {2, 3, 4}


def test_tlru_copy_ttu_preserved():
    timer = FakeTimer()
    ttu = lambda k, v, t: t + 10 * k
    c = cachetools.TLRUCache(5, ttu=ttu, timer=timer)
    c[1] = 1
    c[5] = 5
    o = copy.copy(c)
    assert o.ttu is ttu
    o[2] = 2
    timer.tick(15)
    assert 1 not in o and 2 in o and 5 in o
    assert 1 not in c and 5 in c and 2 not in c


# ---------- shallow semantics ----------

def test_shallow_values_are_same_objects(cls):
    v1, v2 = [1, 2], {"a": 1}
    c = make(cls, maxsize=10)
    c[1] = v1
    c[2] = v2
    o = copy.copy(c)
    assert o[1] is v1
    assert o[2] is v2
    o[1].append(3)
    assert c[1] == [1, 2, 3]


def test_shallow_keys_are_same_objects(cls):
    k = (1, 2)
    c = make(cls, maxsize=10)
    c[k] = "v"
    o = copy.copy(c)
    key_o = next(iter(o))
    key_c = next(iter(c))
    assert key_o is key_c


# ---------- multiple / repeated copies, subclasses ----------

def test_multiple_copies_all_independent(cls):
    c = make(cls, maxsize=10)
    c.update({1: 1, 2: 2})
    a = copy.copy(c)
    b = copy.copy(a)
    a[3] = 3
    b[4] = 4
    c[5] = 5
    assert set(c) == {1, 2, 5}
    assert set(a) == {1, 2, 3}
    assert set(b) == {1, 2, 4}


def test_copy_of_copy_after_eviction(cls):
    c = make(cls, maxsize=2)
    c.update({1: 1, 2: 2})
    c[3] = 3
    o = copy.copy(c)
    assert items(o) == items(c)
    o.clear()
    assert len(c) == 2
    c.clear()
    o[7] = 7
    assert items(o) == {7: 7}
    assert len(c) == 0


def test_subclass_copy_preserved_type_and_attrs():
    class MyCache(cachetools.LRUCache):
        def __missing__(self, key):
            v = self[key] = key * 2
            return v

    c = MyCache(3)
    c.update({1: 1})
    o = copy.copy(c)
    assert type(o) is MyCache
    assert o[5] == 10
    assert 5 not in c
    assert c[6] == 12
    assert 6 not in o


def test_missing_in_copy_does_not_touch_original():
    class MyCache(cachetools.LFUCache):
        def __missing__(self, key):
            self[key] = key
            return key

    c = MyCache(2)
    c[1]
    c[2]
    o = copy.copy(c)
    o[3]
    o[4]
    assert set(c) == {1, 2}
    assert len(o) == 2


def test_large_cache_copy(cls):
    n = 2000
    c = make(cls, maxsize=n)
    for i in range(n):
        c[i] = i
    o = copy.copy(c)
    assert len(o) == n and o.currsize == n
    for i in range(n, n + 500):
        o[i] = i
    assert len(o) == n
    assert len(c) == n and c.currsize == n
    assert set(c) == set(range(n))
    for i in range(0, n, 2):
        del c[i]
    assert len(c) == n - n // 2
    assert len(o) == n
    assert all(o[k] == k for k in list(o))


# ---------- unchanged behaviour ----------

def test_original_still_works_after_copy(cls):
    c = make(cls, maxsize=3)
    c.update({1: 1, 2: 2, 3: 3})
    copy.copy(c)
    c[4] = 4
    assert len(c) == 3 and c.currsize == 3
    assert 4 in c
    assert c.get(99, "d") == "d"
    assert c.pop(4) == 4
    assert c.setdefault(8, 8) == 8


def test_copy_supports_normal_api(cls):
    c = make(cls, maxsize=5)
    c.update({1: 1, 2: 2})
    o = copy.copy(c)
    assert o.get(1) == 1
    assert o.get(9, 0) == 0
    assert o.pop(2) == 2
    assert o.pop(2, None) is None
    with pytest.raises(KeyError):
        o.pop(2)
    with pytest.raises(KeyError):
        o[2]
    assert o.setdefault(3, 33) == 33
    assert o.setdefault(3, 44) == 33
    assert 2 in c


def test_copy_equality_semantics(cls):
    c = make(cls, maxsize=5)
    c.update({1: 1, 2: 2})
    o = copy.copy(c)
    assert o == c or items(o) == items(c)


def test_deepcopy_still_independent(cls):
    c = make(cls, maxsize=5)
    c.update({1: [1], 2: [2]})
    d = copy.deepcopy(c)
    d[3] = [3]
    assert 3 not in c
    assert d[1] == [1] and d[1] is not c[1]
    assert len(c) == 2


def test_pickle_roundtrip_unchanged():
    for cls in (cachetools.Cache, cachetools.FIFOCache, cachetools.LFUCache,
                cachetools.LRUCache):
        c = cls(4)
        c.update({1: 1, 2: 2})
        p = pickle.loads(pickle.dumps(c))
        assert items(p) == {1: 1, 2: 2}
        p[3] = 3
        assert 3 not in c


def test_copy_method_available_variants_independent():
    # copying via the class constructor-style approach should also be independent
    c = cachetools.LRUCache(3)
    c.update({1: 1, 2: 2})
    o = copy.copy(c)
    o.update({3: 3, 4: 4})
    assert set(c) == {1, 2}
    assert set(o) == {2, 3, 4}
