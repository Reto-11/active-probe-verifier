# Contract: srsly

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. For plain files, standard input and gzipped files, the line number N in the error is the 1-based position of the broken line in the input, counting every line, including blank ones.
- S2. For gzipped files, the error is a ValueError with the message 'Invalid JSON on line N: TEXT', where TEXT is the line's UTF-8 decoded text without surrounding whitespace, the same as for plain files.
- S3. Lines that are empty or contain only spaces, tabs and a \n or \r\n line ending are skipped by all three input routes, with or without skip=True, and never yield a record or raise an error.
- S4. With skip=True, broken lines are left out without raising and all other records are returned in order, for all three input routes.
- S5. Without skip=True, records before the broken line are still yielded before the error, and every valid JSON value, including 0, false, null, "", {} and [], is yielded as a record.

Left open (no label may depend on these):
- O1. What happens when a line contains bytes that are not valid UTF-8, including how it is shown in the error message.
- O2. Whether lines made only of other whitespace, such as non-breaking spaces or form feeds, count as blank.
- O3. Whether a lone carriage return or another unusual separator counts as a line break.
- O4. How a byte order mark at the start of the input is handled.
- O5. Whether the original parser error is kept as the cause or context of the ValueError.
