# Contract: cli-helpers

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. A row that is an iterator of any kind gives the same output as the equivalent list row, in every output format and through both format_output and TabularOutputFormatter.format_output, with each row read before the next one is requested from data.
- S2. This applies to each row individually, so iterator rows and ordinary rows can be mixed in any order in the same data.
- S3. The column types inferred for iterator rows are those inferred for the equivalent list rows.
- S4. Whether column_types is omitted or passed, preprocessors can go over an iterator row more than once and see all its values each time, the output matches that for list rows, and passed column types are used as given.
- S5. Rows that are not iterators reach preprocessors as the very same objects the caller passed, whether or not column_types is passed, and a list passed as data is not modified.

Left open (no label may depend on these):
- O1. Which concrete re-iterable type (list, tuple or other) a preprocessor receives in place of an iterator row.
- O2. Which container type a preprocessor receives for data as a whole.
- O3. How to treat row objects that are not iterators themselves but can only be iterated once.
- O4. What happens to cell values that are themselves iterators.
- O5. Any change to how headers given as an iterator are handled.
