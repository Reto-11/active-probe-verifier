# Contract: short-html-row

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. Every short data row is padded at its end with "-" to the width of the widest row, however many cells are missing.
- S2. A short header row is padded the same way; repeated header names are still made unique.
- S3. Rows with colspan count their spanned cells; full rows are unchanged.

Left open (no label may depend on these):
- O1. Several tables of different widths in one document.
- O2. Rows with no cells at all.
