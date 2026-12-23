import itertools
import struct
import time

import pytest

from rosbags.serde import SerdeError
from rosbags.typesys import Stores, get_types_from_msg, get_typestore

LIMIT = 2**16
HUGE = 2**32 - 1
MODES = ['deserialize_ros1', 'ros1_to_cdr']
_ids = itertools.count()


def make(defs):
    pkg = f'lblpkg{next(_ids)}'
    store = get_typestore(Stores.ROS1_NOETIC)
    types = {}
    for short, text in defs.items():
        types.update(get_types_from_msg(text.replace('PKG', pkg), f'{pkg}/msg/{short}'))
    store.register(types)
    return store, pkg


def nm(pkg, short='Top'):
    return f'{pkg}/msg/{short}'


def u32(*vals):
    return b''.join(struct.pack('<I', v) for v in vals)


def call(store, mode, raw, name):
    return getattr(store, mode)(raw, name)


def rejected(store, mode, raw, name):
    with pytest.raises(SerdeError):
        call(store, mode, raw, name)


def rejected_promptly(store, mode, raw, name):
    start = time.monotonic()
    rejected(store, mode, raw, name)
    assert time.monotonic() - start < 5


@pytest.mark.parametrize('mode', MODES)
def test_s1_sequence_boundary(mode):
    store, pkg = make({'Top': 'std_msgs/Empty[] items'})
    out = call(store, mode, u32(LIMIT), nm(pkg))
    if mode == 'deserialize_ros1':
        assert len(out.items) == LIMIT
    rejected(store, mode, u32(LIMIT + 1), nm(pkg))


@pytest.mark.parametrize('mode', MODES)
def test_s1_huge_count_rejected_promptly(mode):
    store, pkg = make({'Top': 'std_msgs/Empty[] items'})
    rejected_promptly(store, mode, u32(HUGE), nm(pkg))


@pytest.mark.parametrize('mode', MODES)
def test_s2_zero_byte_wrapper_counts_with_content(mode):
    store, pkg = make({'W1': 'std_msgs/Empty e', 'Top': 'PKG/W1[] w'})
    out = call(store, mode, u32(LIMIT // 2), nm(pkg))
    if mode == 'deserialize_ros1':
        assert len(out.w) == LIMIT // 2
    rejected(store, mode, u32(LIMIT // 2 + 1), nm(pkg))


@pytest.mark.parametrize('mode', MODES)
def test_s2_fixed_array_inside_zero_byte_message(mode):
    store, pkg = make({'A2': 'std_msgs/Empty[2] e', 'Top': 'PKG/A2[] a\nstd_msgs/Empty[] e'})
    out = call(store, mode, u32(21845, 1), nm(pkg))
    if mode == 'deserialize_ros1':
        assert len(out.a) == 21845
        assert len(out.a[0].e) == 2
        assert len(out.e) == 1
    rejected(store, mode, u32(21845, 2), nm(pkg))


@pytest.mark.parametrize('mode', MODES)
def test_s2_plain_field_inside_byte_message(mode):
    store, pkg = make({'P': 'uint8 v\nstd_msgs/Empty e', 'Top': 'PKG/P[] p'})
    out = call(store, mode, u32(LIMIT) + bytes(LIMIT), nm(pkg))
    if mode == 'deserialize_ros1':
        assert len(out.p) == LIMIT
    rejected(store, mode, u32(LIMIT + 1) + bytes(LIMIT + 1), nm(pkg))


@pytest.mark.parametrize('mode', MODES)
def test_s2_wrapper_field_inside_byte_message(mode):
    store, pkg = make({
        'W1': 'std_msgs/Empty e',
        'B': 'uint8 v\nPKG/W1 w',
        'Top': 'PKG/B[] b',
    })
    n = LIMIT // 2
    call(store, mode, u32(n) + bytes(n), nm(pkg))
    rejected(store, mode, u32(n + 1) + bytes(n + 1), nm(pkg))


@pytest.mark.parametrize('mode', MODES)
def test_s2_three_levels_of_zero_byte_nesting(mode):
    store, pkg = make({
        'W1': 'std_msgs/Empty e',
        'D3': 'PKG/W1 w',
        'Top': 'PKG/D3[] d\nstd_msgs/Empty[] e',
    })
    out = call(store, mode, u32(21845, 1), nm(pkg))
    if mode == 'deserialize_ros1':
        assert len(out.d) == 21845
    rejected(store, mode, u32(21845, 2), nm(pkg))


@pytest.mark.parametrize('mode', MODES)
def test_s2_top_level_fixed_array_counts(mode):
    store, pkg = make({'Top': 'std_msgs/Empty[3] fixed\nstd_msgs/Empty[] items'})
    out = call(store, mode, u32(LIMIT - 3), nm(pkg))
    if mode == 'deserialize_ros1':
        assert len(out.fixed) == 3
        assert len(out.items) == LIMIT - 3
    rejected(store, mode, u32(LIMIT - 2), nm(pkg))


@pytest.mark.parametrize('mode', MODES)
def test_s2_top_level_plain_field_counts(mode):
    store, pkg = make({'Top': 'std_msgs/Empty e\nstd_msgs/Empty[] items'})
    call(store, mode, u32(LIMIT - 1), nm(pkg))
    rejected(store, mode, u32(LIMIT), nm(pkg))


@pytest.mark.parametrize('mode', MODES)
def test_s3_sibling_sequences_share_total(mode):
    store, pkg = make({'Top': 'std_msgs/Empty[] a\nstd_msgs/Empty[] b'})
    out = call(store, mode, u32(LIMIT // 2, LIMIT // 2), nm(pkg))
    if mode == 'deserialize_ros1':
        assert len(out.a) == len(out.b) == LIMIT // 2
    rejected(store, mode, u32(LIMIT // 2, LIMIT // 2 + 1), nm(pkg))
    rejected(store, mode, u32(1, LIMIT), nm(pkg))


@pytest.mark.parametrize('mode', MODES)
def test_s3_nested_sequences_share_total(mode):
    store, pkg = make({'S': 'std_msgs/Empty[] items', 'Top': 'PKG/S[] s'})
    out = call(store, mode, u32(2, 40000, 25536), nm(pkg))
    if mode == 'deserialize_ros1':
        assert [len(x.items) for x in out.s] == [40000, 25536]
    rejected(store, mode, u32(2, 40000, 25537), nm(pkg))
    rejected(store, mode, u32(3, 30000, 30000, 5537), nm(pkg))


@pytest.mark.parametrize('mode', MODES)
def test_s3_limit_independent_of_payload_size(mode):
    store, pkg = make({'Top': 'uint8[] data\nstd_msgs/Empty[] items'})
    big = bytes(1_000_000)
    out = call(store, mode, u32(len(big)) + big + u32(LIMIT), nm(pkg))
    if mode == 'deserialize_ros1':
        assert len(out.data) == len(big)
        assert len(out.items) == LIMIT
    rejected(store, mode, u32(len(big)) + big + u32(LIMIT + 1), nm(pkg))


@pytest.mark.parametrize('mode', MODES)
def test_s3_huge_count_in_nested_or_later_field_prompt(mode):
    store, pkg = make({
        'W1': 'std_msgs/Empty e',
        'S': 'std_msgs/Empty[] items',
        'Top': 'PKG/S[] s\nPKG/W1[] w',
    })
    rejected_promptly(store, mode, u32(1, HUGE, 0), nm(pkg))
    rejected_promptly(store, mode, u32(0, HUGE), nm(pkg))
    rejected_promptly(store, mode, u32(2, 100, HUGE, 0), nm(pkg))


@pytest.mark.parametrize('mode', MODES)
def test_s4_each_call_starts_from_zero(mode):
    store, pkg = make({'Top': 'std_msgs/Empty[] items'})
    rejected(store, mode, u32(LIMIT + 1), nm(pkg))
    call(store, mode, u32(LIMIT), nm(pkg))
    call(store, mode, u32(LIMIT), nm(pkg))
    rejected(store, mode, u32(HUGE), nm(pkg))
    out = call(store, mode, u32(LIMIT), nm(pkg))
    if mode == 'deserialize_ros1':
        assert len(out.items) == LIMIT


def test_s4_independent_across_functions_and_types():
    store, pkg = make({
        'W1': 'std_msgs/Empty e',
        'Top': 'std_msgs/Empty[] items',
        'Other': 'PKG/W1[] w',
    })
    top, other = nm(pkg), nm(pkg, 'Other')
    assert len(store.deserialize_ros1(u32(LIMIT), top).items) == LIMIT
    store.ros1_to_cdr(u32(LIMIT), top)
    assert len(store.deserialize_ros1(u32(LIMIT // 2), other).w) == LIMIT // 2
    with pytest.raises(SerdeError):
        store.ros1_to_cdr(u32(LIMIT // 2 + 1), other)
    with pytest.raises(SerdeError):
        store.deserialize_ros1(u32(LIMIT + 1), top)
    store.ros1_to_cdr(u32(LIMIT // 2), other)
    assert len(store.deserialize_ros1(u32(LIMIT), top).items) == LIMIT


@pytest.mark.parametrize('mode', MODES)
def test_s5_byte_messages_do_not_count(mode):
    store, pkg = make({'P2': 'uint8 v', 'Top': 'PKG/P2[] p\nstd_msgs/Empty[] e'})
    n = 70000
    body = u32(n) + bytes(range(256)) * (n // 256) + bytes(n % 256)
    out = call(store, mode, body + u32(LIMIT), nm(pkg))
    if mode == 'deserialize_ros1':
        assert len(out.p) == n
        assert out.p[5].v == 5
        assert len(out.e) == LIMIT
    rejected(store, mode, body + u32(LIMIT + 1), nm(pkg))


@pytest.mark.parametrize('mode', MODES)
def test_s5_message_with_empty_sequence_does_not_count(mode):
    store, pkg = make({'S': 'std_msgs/Empty[] items', 'Top': 'PKG/S[] s\nstd_msgs/Empty[] e'})
    n = 70000
    body = u32(n) + u32(0) * n
    out = call(store, mode, body + u32(LIMIT), nm(pkg))
    if mode == 'deserialize_ros1':
        assert len(out.s) == n
        assert all(len(x.items) == 0 for x in out.s)
        assert len(out.e) == LIMIT
    rejected(store, mode, body + u32(LIMIT + 1), nm(pkg))


def test_s5_valid_mixed_payload_unchanged():
    store, pkg = make({
        'W1': 'std_msgs/Empty e',
        'Top': 'uint32 a\nstd_msgs/Empty[] e\nstring s\nPKG/W1 w\nint16[] nums',
    })
    top = nm(pkg)
    raw = u32(7, 3) + u32(2) + b'hi' + u32(2) + struct.pack('<hh', -1, 5)
    out = store.deserialize_ros1(raw, top)
    assert out.a == 7
    assert len(out.e) == 3
    assert out.s == 'hi'
    assert list(out.nums) == [-1, 5]
    cdr = bytes(store.ros1_to_cdr(raw, top))
    assert bytes(store.cdr_to_ros1(cdr, top)) == raw
    back = store.deserialize_cdr(cdr, top)
    assert back.a == 7
    assert len(back.e) == 3
    assert back.s == 'hi'
    assert list(back.nums) == [-1, 5]
    assert bytes(store.serialize_ros1(out, top)) == raw


@pytest.mark.parametrize('mode', MODES)
def test_s5_max_sequence_length_still_applies(mode):
    store, pkg = make({'Top': 'std_msgs/Empty[] a\nstd_msgs/Empty[] b'})
    try:
        store.max_sequence_length = 100
    except AttributeError:
        pytest.skip('max_sequence_length not settable')
    call(store, mode, u32(100, 100), nm(pkg))
    rejected(store, mode, u32(101, 0), nm(pkg))
    rejected(store, mode, u32(0, 101), nm(pkg))


def test_s5_serialization_and_cdr_paths_not_limited():
    store, pkg = make({'Top': 'std_msgs/Empty[] items'})
    top = nm(pkg)
    msg = store.deserialize_ros1(u32(LIMIT), top)
    big = type(msg)(list(msg.items) * 2)
    raw = bytes(store.serialize_ros1(big, top))
    assert raw == u32(2 * LIMIT)
    cdr = bytes(store.serialize_cdr(big, top))
    back = store.deserialize_cdr(cdr, top)
    assert len(back.items) == 2 * LIMIT
    assert bytes(store.cdr_to_ros1(cdr, top)) == raw
