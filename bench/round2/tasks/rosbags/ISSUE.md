# Tiny ROS1 payloads can expand into billions of zero-byte messages

Some ROS1 messages take no bytes on the wire: `std_msgs/Empty`, and any message made up only of such messages or fixed-size arrays of them. When a definition contains these, a payload of a few bytes can make `Typestore.deserialize_ros1` and `Typestore.ros1_to_cdr` run practically forever, and deserialization eats all memory along the way.

```python
import struct
from rosbags.typesys import Stores, get_types_from_msg, get_typestore

store = get_typestore(Stores.ROS1_NOETIC)
store.register(get_types_from_msg('std_msgs/Empty[] items', 'x/msg/X'))

payload = struct.pack('<I', 2**32 - 1)     # 4 bytes
store.deserialize_ros1(payload, 'x/msg/X')  # never finishes, memory keeps growing
store.ros1_to_cdr(payload, 'x/msg/X')       # never finishes
```

I expect a `SerdeError`, raised promptly however large the claimed count is.

## Expected behaviour

One call to `deserialize_ros1` or `ros1_to_cdr` should accept at most 65,536 (2**16) zero-byte message instances in total. Exactly 65,536 is still fine; one more raises `SerdeError`.

The total is for the whole message being decoded, not per field or per sequence, and does not depend on the payload size. Every zero-byte instance inside that message counts as one, at any depth, whether it is a sequence element, a fixed-size array element or a plain field. This holds when the message around it carries other data, and also when the message around it is itself zero-byte: a zero-byte message that wraps one `Empty` accounts for two instances.

Each call starts from zero, so earlier calls, successful or not, have no influence on later ones.

## What should stay the same

- Messages that take up bytes do not count, however many there are. A message holding a sequence takes up bytes even if that sequence is empty.
- Valid payloads within the limit give the same results as today.
- The store's existing `max_sequence_length` still applies to sequences of zero-byte messages.
- Serializing to ROS1, and reading or converting from CDR, are not subject to this limit.
