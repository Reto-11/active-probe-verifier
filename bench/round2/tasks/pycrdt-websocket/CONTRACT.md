# Contract: pycrdt-websocket

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. s1: When relaying a document update (made on the server or by a client) fails for some clients with any Exception, immediately or after waiting, the room keeps running in both run modes, all other clients get that update and later ones, and the originating client continues to be served even if its own delivery failed.
- S2. s2: When relaying a client's awareness message (including a leave announcement) fails for some clients with any Exception, all other clients get it and later ones, it takes effect in the room's awareness, and the originating client continues to be served even if its own delivery failed; a leave announcement is still not sent back to its originator.
- S3. s3: A client whose delivery failed remains in room.clients while it is being served, and later messages are still sent to it.
- S4. s4: Each failed delivery is reported on the room's logger as an error record containing the client's path with the original exception as exc_info, and is not passed to exception_handler or on_message_error.
- S5. s5: A failure sending the initial sync message or the reply to a client's sync request still ends that client's serve, removes it from room.clients, and goes to exception_handler, propagating unless the handler returns True.
- S6. s6: A slow client does not hold up delivery to other clients or the processing of further messages, and still gets its messages once it catches up, even when another client's delivery failed.

Left open (no label may depend on these):
- O1. The exact wording of the error record, and whether additional records are logged.
- O2. Whether a failed delivery is retried.
- O3. What happens when writing an update to the YStore fails.
- O4. What happens when send raises something that is not an Exception subclass, such as a cancellation.
- O5. Whether the exception from a failed sync exchange arrives bare or wrapped in an exception group.
