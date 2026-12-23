# Contract: patch-alias

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. Changing `dst` after the call, at any depth, does not change the patch.
- S2. Changing `src` after the call does not change the patch, including values of generated `test` operations.
- S3. Changing values in the patch does not change either document.
- S4. The generated operations are the same as before.

Left open (no label may depend on these):
- O1. Documents that contain themselves.
- O2. Aliasing between two operations of one patch.
- O3. Values that JSON does not have, such as tuples and Decimal (added on review).
- O4. The command line tools.
