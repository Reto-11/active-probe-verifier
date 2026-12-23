import struct

from rosbags.typesys import Stores, get_types_from_msg, get_typestore


def test_s5_wrapper_of_sequence_holder_does_not_count():
    store = get_typestore(Stores.ROS1_NOETIC)
    types = {}
    types.update(get_types_from_msg('std_msgs/Empty[] items', 'w/msg/Holder'))
    types.update(get_types_from_msg('w/Holder h', 'w/msg/Outer'))
    types.update(get_types_from_msg('w/Outer[] outers', 'w/msg/Top'))
    store.register(types)
    count = 70_000
    payload = struct.pack('<I', count) + struct.pack('<I', 0) * count
    msg = store.deserialize_ros1(payload, 'w/msg/Top')
    assert len(msg.outers) == count
    assert len(msg.outers[-1].h.items) == 0
    store.ros1_to_cdr(payload, 'w/msg/Top')
