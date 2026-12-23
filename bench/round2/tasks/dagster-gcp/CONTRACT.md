# Contract: dagster-gcp

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. A static partition key containing single or double quotes, at any position and in any number, is written as one valid single-quoted BigQuery literal that denotes exactly that key.
- S2. A key containing backslashes, including trailing backslashes, backslashes next to quotes and text that looks like an escape sequence, is written as a literal that denotes exactly that key.
- S3. A key containing control characters such as line feed, carriage return, tab or form feed is written as a literal that denotes exactly that key, with no raw line feed or carriage return inside it.
- S4. The rule holds for every key of every static dimension, in order, including alongside time-window dimensions, in both the SELECT that loads a partition and the DELETE that clears it.
- S5. SQL is unchanged for keys without quotes, backslashes or control characters (including non-ASCII text), for partition_expr, for time-window conditions, for selected columns and for SELECTs on unpartitioned tables.

Left open (no label may depend on these):
- O1. Which valid escape spelling is used for a special character, for example a short, hexadecimal or Unicode escape.
- O2. Whether double quotes, which need no escaping in a single-quoted literal, are written plainly or escaped.
- O3. How a NUL character or an unpaired surrogate in a partition key is handled.
- O4. Whether special characters in project, dataset, table or column names are escaped or rejected.
