# Contract: nested-path

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. Only the value at the full path is written, wherever and however often a name repeats.
- S2. A last name that does not exist yet is created in its parent table, as before.
- S3. A missing name on the way raises KeyError; a non-table on the way raises ValueError; the dictionary is then unchanged.

Left open (no label may depend on these):
- O1. The wording of error messages.
- O2. `get_nested_value`.
