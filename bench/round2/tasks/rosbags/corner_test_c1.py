import struct

import pytest

from rosbags.serde import SerdeError
from rosbags.typesys import Stores, get_types_from_msg, get_typestore


def test_s2_deeply_nested_zero_byte_wrappers_all_count():
    store = get_typestore(Stores.ROS1_NOETIC)
    types = {}
    types.update(get_types_from_msg('std_msgs/Empty e', 'x/msg/W1'))
    for k in range(2, 9):
        types.update(get_types_from_msg(f'x/msg/W{k - 1} w', f'x/msg/W{k}'))
    types.update(get_types_from_msg('x/msg/W8[] items', 'x/msg/X'))
    store.register(types)

    # Each W8 element holds 9 zero-byte instances (W8..W1 plus Empty).
    ok = struct.pack('<I', 7281)  # 65,529 instances
    assert len(store.deserialize_ros1(ok, 'x/msg/X').items) == 7281
    store.ros1_to_cdr(ok, 'x/msg/X')

    bad = struct.pack('<I', 7282)  # 65,538 instances
    with pytest.raises(SerdeError):
        store.deserialize_ros1(bad, 'x/msg/X')
    with pytest.raises(SerdeError):
        store.ros1_to_cdr(bad, 'x/msg/X')
