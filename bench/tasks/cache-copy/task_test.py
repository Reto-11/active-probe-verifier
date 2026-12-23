import copy

import cachetools


def test_copy_is_independent():
    cache = cachetools.LRUCache(maxsize=2)
    cache.update({1: 1, 2: 2})
    other = copy.copy(cache)
    other[3] = 3
    assert sorted(cache) == [1, 2] and cache.currsize == 2
    assert len(other) == 2 and other[3] == 3
