# Contract: harfile

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. If any exception (including KeyboardInterrupt, SystemExit and GeneratorExit) leaves the block after at least one entry was added, the output, whether a path or a passed-in file object, has the same content as a normal exit with those entries; the exception propagates, the HAR file is closed, and a passed-in file object stays open.
- S2. If an exception leaves the block and no entry was added to the still open HAR file, the output stays empty, the exception propagates and the HAR file is closed.
- S3. An add_entry call that raises because a value in the entry cannot be serialized to JSON has no effect on the final output, whether the error is caught or ends the block, and wherever the call falls among the other entries.
- S4. add_entry on a HAR file closed by any route (close(), normal exit, exception with or without entries) raises ValueError and leaves the output unchanged.
- S5. Normal exits and explicit close() calls still produce a complete document, with an empty entries list if nothing was added; once closed, a further close() or a later exception in the block does not change the output.

Left open (no label may depend on these):
- O1. What happens when writing to the underlying file itself fails, for example on a full disk or a stream the caller has already closed.
- O2. How to treat values that are accepted today but yield invalid JSON, such as a NaN or infinite time.
- O3. What happens when the file-level creator, browser or comment passed to open() cannot be serialized.
- O4. The wording of the ValueError raised by add_entry on a closed HAR file, and whether it takes precedence over errors caused by invalid entry values.
- O5. What flush() should do on a closed HAR file.
