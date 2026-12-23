import struct

from rosbags.typesys import Stores, get_types_from_msg, get_typestore


def make(inner):
    store = get_typestore(Stores.ROS1_NOETIC)
    types = {}
    types.update(get_types_from_msg(inner, 'witpkg/msg/Inner'))
    types.update(get_types_from_msg('witpkg/Inner[] items', 'witpkg/msg/Top'))
    store.register(types)
    return store


def test_s5_byte_messages_do_not_count_in_other_typestore():
    first = make('std_msgs/Empty e')
    assert len(first.deserialize_ros1(struct.pack('<I', 2), 'witpkg/msg/Top').items) == 2
    first.ros1_to_cdr(struct.pack('<I', 2), 'witpkg/msg/Top')
    second = make('uint8 v')
    count = 70_000
    payload = struct.pack('<I', count) + bytes(count)
    msg = second.deserialize_ros1(payload, 'witpkg/msg/Top')
    assert len(msg.items) == count
    assert msg.items[-1].v == 0
    second.ros1_to_cdr(payload, 'witpkg/msg/Top')
