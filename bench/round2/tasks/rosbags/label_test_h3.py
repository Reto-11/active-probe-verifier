import struct

from rosbags.typesys import Stores, get_types_from_msg, get_typestore


def test_s5_messages_holding_only_strings_do_not_count():
    store = get_typestore(Stores.ROS1_NOETIC)
    types = {}
    types.update(get_types_from_msg('string s', 'w/msg/Named'))
    types.update(get_types_from_msg('w/Named[] items', 'w/msg/Top'))
    store.register(types)
    count = 70_000
    payload = struct.pack('<I', count) + struct.pack('<I', 0) * count
    msg = store.deserialize_ros1(payload, 'w/msg/Top')
    assert len(msg.items) == count
    assert msg.items[-1].s == ''
    cdr = bytes(store.ros1_to_cdr(payload, 'w/msg/Top'))
    assert len(store.deserialize_cdr(cdr, 'w/msg/Top').items) == count
