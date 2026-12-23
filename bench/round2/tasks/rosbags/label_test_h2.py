import struct

from rosbags.typesys import Stores, get_types_from_msg, get_typestore


def test_s5_fixed_array_of_byte_messages_does_not_count():
    store = get_typestore(Stores.ROS1_NOETIC)
    types = {}
    types.update(get_types_from_msg('std_msgs/Bool[2] b', 'w/msg/Pair'))
    types.update(get_types_from_msg('w/Pair[] pairs', 'w/msg/Top'))
    store.register(types)
    count = 70_000
    payload = struct.pack('<I', count) + b'\x01\x00' * count
    msg = store.deserialize_ros1(payload, 'w/msg/Top')
    assert len(msg.pairs) == count
    assert msg.pairs[-1].b[0].data
    assert not msg.pairs[-1].b[1].data
    store.ros1_to_cdr(payload, 'w/msg/Top')
