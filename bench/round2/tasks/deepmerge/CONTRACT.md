# Contract: deepmerge

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. An incoming item that compares equal (==) to a base item is dropped even when the two are spelled differently, such as 1/1.0/True as values or keys at any nesting depth, or nested dicts and sets built in a different order, whichever of the two is in the base list.
- S2. The same holds across types and for user-defined equality: standard library types, container subclasses, set/frozenset, bytes/bytearray and custom __eq__ classes, hashable or not, as items themselves or inside containers, and equality to any single base item is enough.
- S3. An incoming item that is the very same object as a base item is dropped even if it does not equal itself; separate NaN objects are not duplicates.
- S4. Incoming items that are neither identical nor equal to any base item are appended, however similar they look or print.
- S5. Base items stay first, as the same objects, in order and with their own repeats; new items follow in incoming order; lists nested in merged dicts behave the same.
- S6. Items that contain themselves merge without an error when the other list holds the same object or unrelated items.

Left open (no label may depend on these):
- O1. Whether duplicates within the incoming list itself are collapsed when the base list has no equal item.
- O2. What happens when comparing two items raises an exception or returns something that is not a plain boolean.
- O3. How two separate but identically shaped self-containing items are treated, since Python's own == may raise RecursionError on them.
- O4. The running time and memory use of the strategy on large lists.
- O5. How the helper collection behind the strategy behaves when used directly, such as its length, iteration, repr or equality.
