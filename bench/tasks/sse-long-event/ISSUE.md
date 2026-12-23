# One long event kills the whole event stream

`EventSource` reads a server-sent event stream. Our server sometimes sends an
event whose `data:` line is long (a 600,000-character JSON document). Iterating
over the source then raises an error from aiohttp's line reader (`LineTooLong`,
or `ValueError: Chunk too big` on older versions). That event is lost, and so
is every event after it on the stream.

An event with a long line is an event like any other. It should be delivered
whole, whatever its length, and the events before and after it should be
delivered too.
