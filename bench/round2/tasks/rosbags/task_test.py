import struct

import pytest

from rosbags.serde import SerdeError
from rosbags.typesys import Stores, get_types_from_msg, get_typestore

NAME = 'x/msg/X'


@pytest.fixture
def store():
    store = get_typestore(Stores.ROS1_NOETIC)
    store.register(get_types_from_msg('std_msgs/Empty[] items', NAME))
    return store


def test_deserialize_rejects_huge_empty_sequence(store):
    assert len(store.deserialize_ros1(struct.pack('<I', 3), NAME).items) == 3
    with pytest.raises(SerdeError):
        store.deserialize_ros1(struct.pack('<I', 1_000_000), NAME)


def test_ros1_to_cdr_rejects_huge_empty_sequence(store):
    store.ros1_to_cdr(struct.pack('<I', 3), NAME)
    with pytest.raises(SerdeError):
        store.ros1_to_cdr(struct.pack('<I', 1_000_000), NAME)
