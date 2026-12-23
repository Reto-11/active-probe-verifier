import struct

import pytest

from rosbags.serde import SerdeError
from rosbags.typesys import Stores, get_types_from_msg, get_typestore

LIMIT = 2**16
NAME = 'x/msg/X'


def make_store(*defs):
    """Build a store; defs are (typename, msgtext) pairs, dependencies first."""
    store = get_typestore(Stores.ROS1_NOETIC)
    for name, text in defs:
        store.register(get_types_from_msg(text, name))
    return store


def count(n):
    return struct.pack('<I', n)


def _deser(store, payload, name=NAME):
    return store.deserialize_ros1(payload, name)


def _tocdr(store, payload, name=NAME):
    return store.ros1_to_cdr(payload, name)


@pytest.fixture(params=['deserialize', 'to_cdr'])
def run(request):
    return _deser if request.param == 'deserialize' else _tocdr


def seq_store():
    return make_store((NAME, 'std_msgs/Empty[] items'))


def wrapper_defs():
    # W: zero-byte message wrapping one Empty -> 2 instances
    return [('x/msg/W', 'std_msgs/Empty e')]


# ---------------------------------------------------------------- reported case

def test_issue_payload_deserialize_raises():
    store = seq_store()
    with pytest.raises(SerdeError):
        store.deserialize_ros1(struct.pack('<I', 2**32 - 1), NAME)


def test_issue_payload_to_cdr_raises():
    store = seq_store()
    with pytest.raises(SerdeError):
        store.ros1_to_cdr(struct.pack('<I', 2**32 - 1), NAME)


@pytest.mark.parametrize('n', [2**20, 2**24, 2**31, 2**32 - 2, 2**32 - 1])
def test_huge_counts_raise_promptly(run, n):
    with pytest.raises(SerdeError):
        run(seq_store(), count(n))


def test_huge_count_with_large_padding_still_raises(run):
    payload = count(LIMIT + 1) + bytes(1_000_000)
    with pytest.raises(SerdeError):
        run(seq_store(), payload)


# ---------------------------------------------------------------- boundary

def test_sequence_exactly_limit_ok_deserialize():
    msg = _deser(seq_store(), count(LIMIT))
    assert len(msg.items) == LIMIT


def test_sequence_exactly_limit_ok_to_cdr():
    out = _tocdr(seq_store(), count(LIMIT))
    assert out is not None
    assert len(out) >= LIMIT


def test_sequence_limit_plus_one_raises(run):
    with pytest.raises(SerdeError):
        run(seq_store(), count(LIMIT + 1))


@pytest.mark.parametrize('n', [0, 1, 3, 1000, LIMIT - 1])
def test_small_counts_ok(run, n):
    store = seq_store()
    run(store, count(n))
    assert len(store.deserialize_ros1(count(n), NAME).items) == n


def test_roundtrip_through_cdr_at_limit():
    store = seq_store()
    out = bytes(store.ros1_to_cdr(count(LIMIT), NAME))
    assert len(store.deserialize_cdr(out, NAME).items) == LIMIT


def test_failed_call_does_not_affect_later_calls(run):
    store = seq_store()
    for _ in range(3):
        with pytest.raises(SerdeError):
            run(store, count(LIMIT + 1))
        run(store, count(10))


def test_repeated_calls_at_limit_start_from_zero():
    store = seq_store()
    for _ in range(3):
        _tocdr(store, count(LIMIT))
    for _ in range(2):
        assert len(_deser(store, count(LIMIT // 2)).items) == LIMIT // 2


def test_successful_calls_do_not_accumulate(run):
    store = seq_store()
    for _ in range(10):
        run(store, count(LIMIT // 2 + 1))


# ---------------------------------------------------------------- totals across fields

def test_two_sequences_total_exceeds(run):
    store = make_store((NAME, 'std_msgs/Empty[] a\nstd_msgs/Empty[] b'))
    with pytest.raises(SerdeError):
        run(store, count(40000) + count(40000))


def test_two_sequences_total_exactly_limit(run):
    store = make_store((NAME, 'std_msgs/Empty[] a\nstd_msgs/Empty[] b'))
    run(store, count(LIMIT // 2) + count(LIMIT // 2))


def test_two_sequences_total_one_over(run):
    store = make_store((NAME, 'std_msgs/Empty[] a\nstd_msgs/Empty[] b'))
    with pytest.raises(SerdeError):
        run(store, count(LIMIT // 2) + count(LIMIT // 2 + 1))


def test_two_sequences_values():
    store = make_store((NAME, 'std_msgs/Empty[] a\nstd_msgs/Empty[] b'))
    msg = _deser(store, count(3) + count(5))
    assert len(msg.a) == 3
    assert len(msg.b) == 5


def test_plain_fields_count(run):
    store = make_store(
        (NAME, 'std_msgs/Empty a\nstd_msgs/Empty b\nstd_msgs/Empty[] items'),
    )
    run(store, count(LIMIT - 2))
    with pytest.raises(SerdeError):
        run(store, count(LIMIT - 1))


def test_fixed_array_counts(run):
    store = make_store((NAME, 'std_msgs/Empty[10] arr\nstd_msgs/Empty[] items'))
    run(store, count(LIMIT - 10))
    with pytest.raises(SerdeError):
        run(store, count(LIMIT - 9))


def test_fixed_array_and_plain_and_sequence(run):
    store = make_store(
        (NAME, 'std_msgs/Empty one\nstd_msgs/Empty[4] arr\nstd_msgs/Empty[] items'),
    )
    run(store, count(LIMIT - 5))
    with pytest.raises(SerdeError):
        run(store, count(LIMIT - 4))


def test_fixed_array_values():
    store = make_store((NAME, 'std_msgs/Empty[4] arr\nstd_msgs/Empty[] items'))
    msg = _deser(store, count(2))
    assert len(msg.arr) == 4
    assert len(msg.items) == 2


def test_sequences_inside_byte_taking_messages_share_total(run):
    store = make_store(
        ('x/msg/Inner', 'std_msgs/Empty[] es'),
        (NAME, 'x/Inner[] inners'),
    )
    ok = count(2) + count(LIMIT // 2) + count(LIMIT // 2)
    run(store, ok)
    bad = count(2) + count(40000) + count(40000)
    with pytest.raises(SerdeError):
        run(store, bad)
    bad = count(2) + count(LIMIT // 2) + count(LIMIT // 2 + 1)
    with pytest.raises(SerdeError):
        run(store, bad)


# ---------------------------------------------------------------- nested zero-byte messages

def test_wrapper_counts_two(run):
    store = make_store(*wrapper_defs(), (NAME, 'x/W[] items'))
    run(store, count(LIMIT // 2))
    with pytest.raises(SerdeError):
        run(store, count(LIMIT // 2 + 1))


def test_wrapper_values():
    store = make_store(*wrapper_defs(), (NAME, 'x/W[] items'))
    assert len(_deser(store, count(7)).items) == 7


def test_double_wrapper_counts_three(run):
    store = make_store(
        *wrapper_defs(),
        ('x/msg/W2', 'x/W w'),
        (NAME, 'x/W2[] items'),
    )
    run(store, count(LIMIT // 3))  # 21845 * 3 = 65535
    with pytest.raises(SerdeError):
        run(store, count(LIMIT // 3 + 1))  # 65538


def test_wrapper_with_array_counts_each_element(run):
    store = make_store(
        ('x/msg/W', 'std_msgs/Empty[4] es'),
        (NAME, 'x/W[] items'),
    )
    run(store, count(13107))  # 5 each -> 65535
    with pytest.raises(SerdeError):
        run(store, count(13108))


def test_wrapper_with_array_exact_limit(run):
    store = make_store(
        ('x/msg/W', 'std_msgs/Empty[3] es'),
        (NAME, 'x/W[] items'),
    )
    run(store, count(LIMIT // 4))  # 4 each -> exactly 65536
    with pytest.raises(SerdeError):
        run(store, count(LIMIT // 4 + 1))


def test_wrapper_array_of_wrappers(run):
    store = make_store(
        *wrapper_defs(),
        ('x/msg/V', 'x/W[2] ws'),  # 1 + 2*2 = 5 per V? V itself + 2 W + 2 Empty -> 5
        (NAME, 'x/V[] items'),
    )
    run(store, count(13107))  # 65535
    with pytest.raises(SerdeError):
        run(store, count(13108))


def test_wrapper_extra_top_level_field_counts(run):
    store = make_store(
        *wrapper_defs(),
        (NAME, 'x/W w\nstd_msgs/Empty[] items'),
    )
    run(store, count(LIMIT - 2))
    with pytest.raises(SerdeError):
        run(store, count(LIMIT - 1))


def test_top_level_zero_byte_messages_ok():
    store = make_store(
        *wrapper_defs(),
        ('x/msg/A', 'std_msgs/Empty[5] arr'),
    )
    store.deserialize_ros1(b'', 'x/msg/W')
    store.deserialize_ros1(b'', 'x/msg/A')
    store.ros1_to_cdr(b'', 'x/msg/W')
    store.ros1_to_cdr(b'', 'x/msg/A')
    store.deserialize_ros1(b'', 'std_msgs/msg/Empty')


def test_large_fixed_array_wrapper_in_sequence(run):
    store = make_store(
        ('x/msg/W', 'std_msgs/Empty[256] es'),  # 257 per instance
        (NAME, 'x/W[] items'),
    )
    run(store, count(255))  # 65535
    with pytest.raises(SerdeError):
        run(store, count(256))  # 65792


# ---------------------------------------------------------------- zero-byte inside byte-taking messages

def test_empty_inside_message_with_data_counts(run):
    store = make_store(
        ('x/msg/M', 'std_msgs/Empty e\nuint8 v'),
        (NAME, 'x/M[] items'),
    )
    run(store, count(LIMIT) + bytes(LIMIT))
    with pytest.raises(SerdeError):
        run(store, count(LIMIT + 1) + bytes(LIMIT + 1))


def test_empty_inside_message_with_data_values():
    store = make_store(
        ('x/msg/M', 'std_msgs/Empty e\nuint8 v'),
        (NAME, 'x/M[] items'),
    )
    msg = _deser(store, count(3) + bytes([1, 2, 3]))
    assert [m.v for m in msg.items] == [1, 2, 3]


def test_empty_inside_data_message_counts_across_levels(run):
    store = make_store(
        ('x/msg/M', 'std_msgs/Empty e\nuint8 v'),
        (NAME, 'x/M[] a\nstd_msgs/Empty[] b'),
    )
    n = 30000
    run(store, count(n) + bytes(n) + count(LIMIT - n))
    with pytest.raises(SerdeError):
        run(store, count(n) + bytes(n) + count(LIMIT - n + 1))


# ---------------------------------------------------------------- unchanged behaviour

def test_byte_taking_messages_do_not_count(run):
    store = make_store(
        ('x/msg/M', 'uint8 v'),
        (NAME, 'x/M[] items'),
    )
    n = 100_000
    run(store, count(n) + bytes(n))


def test_messages_with_empty_sequence_take_bytes(run):
    store = make_store(
        ('x/msg/S', 'std_msgs/Empty[] es'),
        (NAME, 'x/S[] items'),
    )
    n = 70_000
    payload = count(n) + count(0) * n
    run(store, payload)


def test_empty_sequence_wrapper_values():
    store = make_store(
        ('x/msg/S', 'std_msgs/Empty[] es'),
        (NAME, 'x/S[] items'),
    )
    msg = _deser(store, count(3) + count(0) * 3)
    assert len(msg.items) == 3
    assert all(len(s.es) == 0 for s in msg.items)


def test_primitive_arrays_unaffected(run):
    store = make_store((NAME, 'uint8[] data\nstring[] names'))
    n = 200_000
    run(store, count(n) + bytes(n) + count(0))


def test_valid_payload_values_unchanged():
    store = make_store(
        ('x/msg/M', 'std_msgs/Empty e\nuint8 v'),
        (NAME, 'int32 a\nstd_msgs/Empty[] es\nx/M[] ms\nstring s'),
    )
    payload = (
        struct.pack('<i', -5)
        + count(4)
        + count(2)
        + bytes([9, 8])
        + count(2)
        + b'hi'
    )
    msg = _deser(store, payload)
    assert msg.a == -5
    assert len(msg.es) == 4
    assert [m.v for m in msg.ms] == [9, 8]
    assert msg.s == 'hi'


def test_to_cdr_valid_payload_roundtrip():
    store = make_store((NAME, 'int32 a\nstd_msgs/Empty[] es\nstring s'))
    payload = struct.pack('<i', 42) + count(5) + count(3) + b'abc'
    cdr = bytes(store.ros1_to_cdr(payload, NAME))
    msg = store.deserialize_cdr(cdr, NAME)
    assert msg.a == 42
    assert len(msg.es) == 5
    assert msg.s == 'abc'


def test_max_sequence_length_still_applies(run):
    store = seq_store()
    try:
        store.max_sequence_length = 100
    except (AttributeError, TypeError):
        pytest.skip('max_sequence_length not settable')
    run(store, count(100))
    with pytest.raises(SerdeError):
        run(store, count(101))


# ---------------------------------------------------------------- not subject to limit

def _big_message(store, n):
    empty = store.types['std_msgs/msg/Empty']
    return store.types[NAME]([empty() for _ in range(n)])


def test_serialize_ros1_not_limited():
    store = seq_store()
    n = LIMIT + 5000
    raw = bytes(store.serialize_ros1(_big_message(store, n), NAME))
    assert raw == count(n)


def test_cdr_serialize_deserialize_not_limited():
    store = seq_store()
    n = LIMIT + 5000
    raw = bytes(store.serialize_cdr(_big_message(store, n), NAME))
    assert len(store.deserialize_cdr(raw, NAME).items) == n


def test_cdr_to_ros1_not_limited():
    store = seq_store()
    n = LIMIT + 5000
    raw = bytes(store.serialize_cdr(_big_message(store, n), NAME))
    out = bytes(store.cdr_to_ros1(raw, NAME))
    assert out == count(n)


def test_limit_applies_only_to_ros1_input_after_cdr_big_message():
    store = seq_store()
    n = LIMIT + 10
    ros1 = bytes(store.serialize_ros1(_big_message(store, n), NAME))
    with pytest.raises(SerdeError):
        store.deserialize_ros1(ros1, NAME)
    with pytest.raises(SerdeError):
        store.ros1_to_cdr(ros1, NAME)
