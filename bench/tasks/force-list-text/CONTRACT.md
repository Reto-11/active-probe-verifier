# Contract: force-list-text

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. A one-string list under the text key is written as that string, at any depth, with any cdata_key.
- S2. The text is still escaped, and invalid characters still raise ValueError.
- S3. Text that is a plain string, number, bool or None is written as before.

Left open (no label may depend on these):
- O1. Text lists with zero, two or more entries, or with entries that are not strings.
- O2. Attributes.
