# Contract: rosbags

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. S1: For both deserialize_ros1 and ros1_to_cdr, a sequence of zero-byte messages is accepted up to exactly 65,536 instances; more raises SerdeError, promptly even for a claimed count of 2**32 - 1.
- S2. S2: Every zero-byte instance counts as one, whether sequence element, fixed-size array element or plain field, at any depth, inside messages with other data and inside other zero-byte messages (wrapper and content both count).
- S3. S3: The limit is a total over the whole decoded message, shared by sibling fields, nested sequences and arrays, and is independent of payload size.
- S4. S4: Each call starts from zero; earlier successful or rejected calls do not affect later ones.
- S5. S5: Messages that take up bytes never count, payloads within the limit decode as before, max_sequence_length still applies, and ROS1 serialization and reading or converting from CDR are not limited.

Left open (no label may depend on these):
- O1. Whether the limit is configurable, and under what name.
- O2. The wording of the SerdeError, and which check reports first when both max_sequence_length and the zero-byte limit are exceeded.
- O3. What happens when a sequence of messages that do take up bytes claims more elements than the payload can hold.
- O4. Whether a definition with an enormous fixed-size array of zero-byte messages is already rejected at registration, and how long preparing such a type may take.
- O5. Whether the top-level message itself counts when it is a zero-byte type.
