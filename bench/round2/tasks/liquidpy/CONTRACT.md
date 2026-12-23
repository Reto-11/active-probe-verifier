# Contract: liquidpy

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. In a sandboxed environment, attr, map and liquid_map give None for any attribute the sandbox policy refuses (in that item's position for map and liquid_map), without failing the render.
- S2. In a sandboxed environment, where treats a refused attribute as missing: it compares the requested value with None, so the real value never matches and None does.
- S3. The decision is made by the active environment's own policy, for sandboxed=True and for a sandboxed env passed in, including subclasses overriding is_safe_attribute to be stricter, more permissive or dependent on the object or value.
- S4. In a sandbox, item lookup by key or index still comes first and is not subject to the attribute policy, allowed attributes are still returned, and missing keys, attributes and out-of-range indexes give None.
- S5. Without a sandbox the filters behave as before, including reading private attributes.

Left open (no label may depend on these):
- O1. How property-reading filters behave in the other modes (jekyll, shopify, wild), and whether wild mode may be combined with a sandbox at all.
- O2. Whether the code of a property is executed before the policy refuses it.
- O3. What happens when a method obtained through these filters, such as a string's format, is then called by the template.
- O4. The Python signature of the filter functions when they are called directly rather than from a template.
