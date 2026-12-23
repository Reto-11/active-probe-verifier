# Contract: sseclient-py

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. CRLF, lone LF and lone CR are equivalent line endings that can be mixed freely, a CR directly followed by an LF is one ending, and an empty line ends the event whichever endings are involved.
- S2. The division of the stream into chunks, including splits inside a CRLF or a BOM and empty chunks, never affects the resulting events.
- S3. An event is delivered as soon as the received bytes complete its empty line, including when that line ends in a CR at the end of a chunk, without reading another chunk.
- S4. One UTF-8 BOM at the very start of the stream is ignored, whatever the first line contains.
- S5. U+FEFF anywhere else, including a second one directly after the first, is an ordinary character: kept in values, and making a field name unknown.
- S6. Other parsing is unchanged: no other character ends a line, data lines are joined with a newline, comments and events without data produce nothing, and an unfinished event at the end of the stream is delivered.

Left open (no label may depend on these):
- O1. How a byte order mark is treated when char_enc is something other than UTF-8.
- O2. Whether calling events() a second time on the same client treats the remaining data as the start of a new stream.
- O3. Whether a line containing only spaces or tabs should count as an empty line.
- O4. What happens when the stream contains bytes that cannot be decoded.
