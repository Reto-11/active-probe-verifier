# Contract: cache-copy

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. After copy.copy, changes to one cache (set, delete, evict, clear, expire) never affect the other, for all seven classes.
- S2. The copy has the same items, maxsize, currsize and getsizeof, and evicts in the same order as the original would.
- S3. Keys and values are the same objects in both (shallow copy).
- S4. Time-based expiry works in the copy.

Left open (no label may depend on these):
- O1. copy.deepcopy and pickling.
- O2. Copies of user subclasses with extra attributes.
- O3. Very large LFU caches and recursion limits.
