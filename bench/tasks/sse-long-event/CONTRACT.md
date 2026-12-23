# Contract: sse-long-event

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. An event with a data line of any length is delivered as one event with its full data.
- S2. Events before and after a long event are delivered, in order.
- S3. Ordinary streams read as before: several `data:` lines join with a newline, comment lines are ignored, `event:` and `id:` are kept, CRLF line ends are accepted.
- S4. Data is decoded correctly whatever the network chunk boundaries are.

Left open (no label may depend on these):
- O1. How lines are buffered, and any new private name.
- O2. What happens to a last line that has no newline before the stream ends.
- O3. A carriage return inside a line (added on review: the SSE standard calls it a line end, the old code did not).
- O4. Memory limits a caller might want to configure.
