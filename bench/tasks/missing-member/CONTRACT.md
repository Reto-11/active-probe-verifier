# Contract: missing-member

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. A lookup never changes a mapping that has a `__missing__`, at any depth.
- S2. A missing member of such a mapping gives the default, or JsonPointerException without one.
- S3. Present members resolve as before, including None, 0, "" and empty containers.
- S4. Objects that are not mappings but define `__getitem__` still resolve.

Left open (no label may depend on these):
- O1. `set_pointer(..., create=True)` on such mappings.
- O2. Error message wording.
