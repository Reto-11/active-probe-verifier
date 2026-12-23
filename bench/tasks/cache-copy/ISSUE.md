# A copied cache shares its state with the original

`copy.copy(cache)` returns an object that still shares its internal storage with
the original:

    cache = cachetools.LRUCache(maxsize=2)
    cache.update({1: 1, 2: 2})
    other = copy.copy(cache)
    other[3] = 3        # evicts 1 from `cache` too, and corrupts its size

A copy should be an independent cache with the same contents, size limits and
eviction state: using, filling, or emptying one must not affect the other. As
usual for `copy.copy`, the copy is shallow: the keys and values themselves are
the same objects in both.

This applies to every cache class: `Cache`, `FIFOCache`, `LFUCache`, `LRUCache`,
`RRCache`, `TTLCache` and `TLRUCache`.
