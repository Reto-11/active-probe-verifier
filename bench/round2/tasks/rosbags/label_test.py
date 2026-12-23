import signal
import struct
from contextlib import contextmanager

import pytest

from rosbags.serde import SerdeError
from rosbags.typesys import Stores, get_types_from_msg, get_typestore

LIMIT = 65536
NAME = 'x/msg/X'

DEFS = {
    'x/msg/Wrapper': 'std_msgs/Empty e',
    'x/msg/Deep': 'x/Wrapper w',
    'x/msg/Block': 'std_msgs/Empty[256] cells',
    'x/msg/Mixed': 'uint8 a\nstd_msgs/Empty e',
    'x/msg/Grid': 'uint8 id\nstd_msgs/Empty[256] cells',
    'x/msg/Holder': 'std_msgs/Empty[] items',
}

both_paths = pytest.mark.parametrize('convert', [False, True], ids=['deserialize', 'to_cdr'])


def u32(value):
    return struct.pack('<I', value)


def make_store(text):
    store = get_typestore(Stores.ROS1_NOETIC)
    types = {}
    for name, definition in DEFS.items():
        types.update(get_types_from_msg(definition, name))
    types.update(get_types_from_msg(text, NAME))
    store.register(types)
    return store


def process(store, payload, convert):
    if convert:
        return store.ros1_to_cdr(payload, NAME)
    return store.deserialize_ros1(payload, NAME)


def decode(store, payload, convert):
    result = process(store, payload, convert)
    if convert:
        return store.deserialize_cdr(bytes(result), NAME)
    return result


def assert_rejected(store, payload, convert):
    with pytest.raises(SerdeError):
        process(store, payload, convert)


@contextmanager
def deadline(seconds):
    def expire(signum, frame):
        raise AssertionError('call did not finish promptly')

    previous = signal.signal(signal.SIGALRM, expire)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


@both_paths
def test_s1_sequence_at_limit_accepted(convert):
    store = make_store('std_msgs/Empty[] items')
    assert len(decode(store, u32(LIMIT), convert).items) == LIMIT


@both_paths
def test_s1_sequence_over_limit_rejected(convert):
    store = make_store('std_msgs/Empty[] items')
    assert_rejected(store, u32(LIMIT + 1), convert)


@both_paths
def test_s1_maximum_count_rejected_promptly(convert):
    store = make_store('std_msgs/Empty[] items')
    process(store, u32(1), convert)
    with deadline(2):
        assert_rejected(store, u32(2**32 - 1), convert)


@both_paths
@pytest.mark.parametrize(
    ('element', 'data', 'accepted'),
    [
        ('Wrapper', b'', LIMIT // 2),
        ('Deep', b'', LIMIT // 3),
        ('Block', b'', LIMIT // 257),
        ('Mixed', b'\x07', LIMIT),
        ('Grid', b'\x07', LIMIT // 256),
    ],
    ids=['wrapper', 'deep', 'array_in_empty', 'field_with_data', 'array_with_data'],
)
def test_s2_every_instance_counts(element, data, accepted, convert):
    store = make_store(f'x/{element}[] items')
    msg = decode(store, u32(accepted) + data * accepted, convert)
    assert len(msg.items) == accepted
    rejected = accepted + 1
    assert_rejected(store, u32(rejected) + data * rejected, convert)


@both_paths
def test_s3_sibling_sequences_share_limit(convert):
    store = make_store('std_msgs/Empty[] a\nuint8[] data\nx/Holder b')
    half = LIMIT // 2
    data = u32(100_000) + bytes(100_000)
    msg = decode(store, u32(half) + data + u32(half), convert)
    assert len(msg.a) == half
    assert len(msg.b.items) == half
    assert_rejected(store, u32(half) + data + u32(half + 1), convert)


@both_paths
def test_s3_nested_sequences_share_limit(convert):
    store = make_store('x/Holder[] holders')
    quarter = LIMIT // 4
    msg = decode(store, u32(4) + u32(quarter) * 4, convert)
    assert [len(x.items) for x in msg.holders] == [quarter] * 4
    assert_rejected(store, u32(4) + u32(quarter) * 3 + u32(quarter + 1), convert)


@both_paths
def test_s3_sequences_in_fixed_array_share_limit(convert):
    store = make_store('x/Holder[2] holders')
    half = LIMIT // 2
    msg = decode(store, u32(half) * 2, convert)
    assert [len(x.items) for x in msg.holders] == [half] * 2
    assert_rejected(store, u32(half) + u32(half + 1), convert)


@both_paths
def test_s3_all_forms_share_limit(convert):
    store = make_store('std_msgs/Empty one\nstd_msgs/Empty[3] three\nstd_msgs/Empty[] items')
    msg = decode(store, u32(LIMIT - 4), convert)
    assert len(msg.three) == 3
    assert len(msg.items) == LIMIT - 4
    assert_rejected(store, u32(LIMIT - 3), convert)


@both_paths
def test_s4_calls_are_independent(convert):
    store = make_store('std_msgs/Empty[] items')
    for _ in range(2):
        assert len(decode(store, u32(LIMIT), convert).items) == LIMIT
        assert_rejected(store, u32(LIMIT + 1), convert)
    assert len(decode(store, u32(LIMIT), convert).items) == LIMIT


@both_paths
def test_s5_messages_with_bytes_do_not_count(convert):
    store = make_store('std_msgs/Bool[] items\nstd_msgs/Empty[] empties')
    count = 70_000
    msg = decode(store, u32(count) + b'\x01' * count + u32(LIMIT), convert)
    assert len(msg.items) == count
    assert msg.items[-1].data
    assert len(msg.empties) == LIMIT


@both_paths
def test_s5_holders_of_empty_sequences_do_not_count(convert):
    store = make_store('x/Holder[] holders')
    count = 70_000
    msg = decode(store, u32(count) + u32(0) * count, convert)
    assert len(msg.holders) == count
    assert len(msg.holders[-1].items) == 0


@both_paths
def test_s5_small_payload_values_preserved(convert):
    store = make_store('uint8 a\nstd_msgs/Empty[3] arr\nstd_msgs/Empty[] seq\nuint32 b\nstring c')
    payload = b'\x05' + u32(2) + u32(123456) + u32(2) + b'hi'
    msg = decode(store, payload, convert)
    assert (msg.a, len(msg.arr), len(msg.seq), msg.b, msg.c) == (5, 3, 2, 123456, 'hi')


@both_paths
def test_s5_max_sequence_length_still_applies(convert):
    store = make_store('std_msgs/Empty[] items')
    store.max_sequence_length = 5
    assert len(decode(store, u32(5), convert).items) == 5
    assert_rejected(store, u32(6), convert)


def make_large_message(store, count):
    empty = store.types['std_msgs/msg/Empty']()
    return store.types[NAME]([empty] * count)


def test_s5_serialize_ros1_not_limited():
    store = make_store('std_msgs/Empty[] items')
    message = make_large_message(store, 70_000)
    assert bytes(store.serialize_ros1(message, NAME)) == u32(70_000)


def test_s5_cdr_input_not_limited():
    store = make_store('std_msgs/Empty[] items')
    cdr = bytes(store.serialize_cdr(make_large_message(store, 70_000), NAME))
    assert len(store.deserialize_cdr(cdr, NAME).items) == 70_000
    assert bytes(store.cdr_to_ros1(cdr, NAME)) == u32(70_000)
