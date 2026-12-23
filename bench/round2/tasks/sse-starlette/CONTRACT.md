# Contract: sse-starlette

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. A boolean retry (True or False) is refused with TypeError by the time the event is encoded, whether it came through ServerSentEvent, JSONServerSentEvent, a dict event or assignment to the retry attribute.
- S2. A negative integer retry is refused with ValueError by the time the event is encoded, through the same routes.
- S3. Zero and positive integer retry values are still written exactly as before, and None still produces no retry field.
- S4. Retry values of other non-integer types, such as strings and floats, are still refused with TypeError.
- S5. A bytearray chunk passed to ensure_bytes or yielded from an EventSourceResponse comes out byte for byte as a real bytes object that is independent of later changes to the buffer.
- S6. bytes, memoryview, string, dict, event object and other chunks produce the same output as before.

Left open (no label may depend on these):
- O1. Whether an invalid retry is refused when the event is constructed or only when it is encoded.
- O2. The wording of the error messages.
- O3. How integer subclasses other than bool, such as IntEnum members, are treated as retry values.
- O4. How a bytearray used as the data field of an event or dict, rather than as a whole chunk, is rendered.
- O5. How an EventSourceResponse reports a refused retry value in the middle of a stream.
