# Contract: empty-path

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. An empty string gives None; so do null and missing values.
- S2. Non-empty strings give the same path as before.
- S3. Values of a wrong type, including falsy ones, raise ConfigTypeError.
- S4. An empty string in a higher-priority source hides a lower one.
- S5. as_path, as_filename and the templates are unchanged for an empty string.

Left open (no label may depend on these):
- O1. Strings of only white space.
