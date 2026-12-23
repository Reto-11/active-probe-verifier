# Contract: mistralai-otel-observability

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. In non-recursive mode, in-place edits by the callback never change the caller's data, at any depth and in any nesting of dicts, lists and tuples.
- S2. That protection holds for every field the callback is invoked for and whatever the callback does next: returns the edited value, returns something else, returns None, raises (the exception still propagates), or edits a kept value later; transforming the same data again starts from the original data.
- S3. The callback's return value is the result, including in-place edits made to the returned value, and None gives None.
- S4. The non-recursive callback is called once per field with the field name and the whole value, equal to the original and with the same built-in types at every level.
- S5. span.name is returned untouched without calling the callback, and recursive=True keeps its per-leaf behaviour: None drops only that leaf, existing None values are kept, and the caller's data is unchanged.

Left open (no label may depend on these):
- O1. What happens when a value contains objects that cannot be copied, such as locks or read-only mapping proxies.
- O2. Whether custom dict, list or other container subclasses keep their exact class when handed to the callback.
- O3. Whether an object referenced from two places in the value is still one shared object in what the callback receives.
- O4. Whether immutable values such as strings or tuples of numbers reach the callback as the identical object or as an equal one.
