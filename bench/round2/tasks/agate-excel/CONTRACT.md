# Contract: agate-excel

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. S1: In a column mixing date cells with text, number, boolean or error cells, every date cell is loaded as the date Excel shows, at any position in the column and in any number of columns.
- S2. S2: In the default text column, a date at midnight reads YYYY-MM-DD regardless of cell format, and a date with a time reads YYYY-MM-DD HH:MM:SS.
- S3. S3: The conversion is correct for both the 1900 and 1904 date systems, and for paths, file objects, sheet selection, skip_lines, header and row_limit.
- S4. S4: When column_types requests a date or datetime type for a mixed column, the correct dates are returned and null-like text such as n/a becomes null.
- S5. S5: Mixed columns remain Text by default, their non-date cells keep their current values and their empty cells remain null; date-only columns (with or without empty cells) and columns without dates keep their current types and values.

Left open (no label may depend on these):
- O1. How time-only cells, or date cells whose stored value is zero, are represented in a mixed column.
- O2. How date cells used as column headers are named.
- O3. What happens to fractions of a second in date cells.
- O4. What happens with date-formatted cells whose value is negative or outside the supported date range.
