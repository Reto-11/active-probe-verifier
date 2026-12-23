import copy
from types import SimpleNamespace

import pytest

from mistralai.observability.otel.redaction import CallbackRedactionPolicy


def ctx(field='gen_ai.tool.call.result'):
    return SimpleNamespace(field=field)


def assert_same_shape(actual, expected):
    assert type(actual) is type(expected), (actual, expected)
    if isinstance(expected, dict):
        assert set(actual.keys()) == set(expected.keys())
        for key in expected:
            assert_same_shape(actual[key], expected[key])
    elif isinstance(expected, (list, tuple)):
        assert len(actual) == len(expected)
        for a, e in zip(actual, expected):
            assert_same_shape(a, e)
    else:
        assert actual == expected


def make_data():
    return {
        'id': 'acct-42',
        'secret': 's3cr3t',
        'n': 7,
        'ratio': 0.5,
        'flag': True,
        'none': None,
        'raw': b'raw-bytes',
        'tags': ['a', 'b', {'secret': 'x', 'keep': 1}],
        'pair': ({'secret': 't', 'k': [1, 2]}, [3, {'secret': 'u'}]),
        'deep': {'l1': {'l2': [{'l3': ({'secret': 'v', 'items': [1, [2, [3]]]},)}]}},
    }


def vandalize(value):
    if isinstance(value, dict):
        for item in list(value.values()):
            vandalize(item)
        value.pop('secret', None)
        value['added'] = True
    elif isinstance(value, list):
        for item in list(value):
            vandalize(item)
        value.append('added')
    elif isinstance(value, tuple):
        for item in value:
            vandalize(item)


def vandalize_and_return(_key, value):
    vandalize(value)
    return value


def build_deep(depth):
    value = {'secret': 'bottom', 'leaf': [1]}
    for i in range(depth):
        if i % 3 == 0:
            value = [value]
        elif i % 3 == 1:
            value = {'x': value}
        else:
            value = (value,)
    return value


class Boom(Exception):
    pass


def test_s1_vandalizing_callback_leaves_nested_data_unchanged():
    data = make_data()
    snapshot = copy.deepcopy(data)
    CallbackRedactionPolicy(vandalize_and_return).transform(data, context=ctx())
    assert data == snapshot
    assert_same_shape(data, snapshot)


def test_s1_inner_containers_held_by_caller_are_unchanged():
    data = make_data()
    tags = data['tags']
    inner = data['deep']['l1']['l2'][0]['l3'][0]
    pair_list = data['pair'][1]
    CallbackRedactionPolicy(vandalize_and_return).transform(data, context=ctx())
    assert tags == ['a', 'b', {'secret': 'x', 'keep': 1}]
    assert inner == {'secret': 'v', 'items': [1, [2, [3]]]}
    assert pair_list == [3, {'secret': 'u'}]


def test_s1_top_level_list_is_not_cleared():
    data = [{'secret': 1}, [1, 2], ({'a': [1]},)]
    snapshot = copy.deepcopy(data)

    def callback(_key, value):
        vandalize(value)
        value.clear()
        return value

    result = CallbackRedactionPolicy(callback).transform(data, context=ctx())
    assert result == []
    assert data == snapshot


def test_s1_top_level_tuple_with_mutable_members():
    data = ([1, 2], {'secret': 'k', 'nested': ({'secret': 'z'},)}, 'text')
    snapshot = copy.deepcopy(data)
    CallbackRedactionPolicy(vandalize_and_return).transform(data, context=ctx())
    assert data == snapshot
    assert_same_shape(data, snapshot)


def test_s1_very_deep_nesting_is_protected():
    data = build_deep(60)
    snapshot = copy.deepcopy(data)
    CallbackRedactionPolicy(vandalize_and_return).transform(data, context=ctx())
    assert data == snapshot
    assert_same_shape(data, snapshot)


def test_s1_reorder_replace_and_delete_do_not_leak():
    data = make_data()
    snapshot = copy.deepcopy(data)

    def callback(_key, value):
        value['tags'].reverse()
        value['tags'][0]['keep'] = 999
        del value['pair'][0]['k'][0]
        value['pair'][1][1]['secret'] = 'changed'
        value['deep']['l1']['l2'].insert(0, 'new')
        value['id'] = 'other'
        return value

    CallbackRedactionPolicy(callback).transform(data, context=ctx())
    assert data == snapshot


def test_s1_empty_containers_stay_empty():
    data = {'a': {}, 'b': [], 'c': (), 'd': [[], {}]}
    snapshot = copy.deepcopy(data)
    CallbackRedactionPolicy(vandalize_and_return).transform(data, context=ctx())
    assert data == snapshot
    assert_same_shape(data, snapshot)


@pytest.mark.parametrize('replacement', ['[MASKED]', None, {'x': 1}, [1, 2]])
def test_s2_returning_other_value_still_protects_data(replacement):
    data = make_data()
    snapshot = copy.deepcopy(data)

    def callback(_key, value):
        vandalize(value)
        return replacement

    result = CallbackRedactionPolicy(callback).transform(data, context=ctx())
    assert result == replacement
    assert data == snapshot


def test_s2_raising_callback_propagates_and_protects_data():
    data = make_data()
    snapshot = copy.deepcopy(data)

    def callback(_key, value):
        vandalize(value)
        raise Boom('nope')

    with pytest.raises(Boom):
        CallbackRedactionPolicy(callback).transform(data, context=ctx())
    assert data == snapshot


def test_s2_after_raise_next_transform_sees_original():
    data = make_data()
    snapshot = copy.deepcopy(data)
    seen = []
    state = {'raise': True}

    def callback(_key, value):
        seen.append(copy.deepcopy(value))
        vandalize(value)
        if state['raise']:
            raise Boom('first')
        return value

    policy = CallbackRedactionPolicy(callback)
    with pytest.raises(Boom):
        policy.transform(data, context=ctx())
    state['raise'] = False
    policy.transform(data, context=ctx())
    assert seen[0] == snapshot
    assert seen[1] == snapshot
    assert data == snapshot


def test_s2_kept_value_edited_later_does_not_change_data():
    data = make_data()
    snapshot = copy.deepcopy(data)
    kept = []

    def callback(_key, value):
        kept.append(value)
        return '[MASKED]'

    result = CallbackRedactionPolicy(callback).transform(data, context=ctx())
    assert result == '[MASKED]'
    vandalize(kept[0])
    kept[0]['tags'].clear()
    kept[0].clear()
    assert data == snapshot


def test_s2_kept_returned_value_edited_later_does_not_change_data():
    data = make_data()
    snapshot = copy.deepcopy(data)
    kept = []

    def callback(_key, value):
        kept.append(value)
        return value

    CallbackRedactionPolicy(callback).transform(data, context=ctx())
    vandalize(kept[0])
    assert data == snapshot


@pytest.mark.parametrize(
    'field',
    ['gen_ai.tool.call.result', 'gen_ai.input.messages', 'http.request.body', 'status.description', 'custom.field', ''],
)
def test_s2_every_field_is_protected(field):
    data = make_data()
    snapshot = copy.deepcopy(data)
    keys = []

    def callback(key, value):
        keys.append(key)
        vandalize(value)
        return value

    CallbackRedactionPolicy(callback).transform(data, context=ctx(field))
    assert keys == [field]
    assert data == snapshot


def test_s2_repeated_transform_starts_from_original():
    data = make_data()
    snapshot = copy.deepcopy(data)
    seen = []

    def callback(_key, value):
        seen.append(copy.deepcopy(value))
        vandalize(value)
        return value

    policy = CallbackRedactionPolicy(callback)
    results = [policy.transform(data, context=ctx()) for _ in range(3)]
    for received in seen:
        assert received == snapshot
        assert_same_shape(received, snapshot)
    expected = copy.deepcopy(snapshot)
    vandalize(expected)
    for result in results:
        assert result == expected
    assert data == snapshot


def test_s2_different_fields_in_sequence_on_same_data():
    data = make_data()
    snapshot = copy.deepcopy(data)
    seen = []

    def callback(key, value):
        seen.append((key, copy.deepcopy(value)))
        vandalize(value)
        return value

    policy = CallbackRedactionPolicy(callback)
    for field in ['gen_ai.tool.call.result', 'gen_ai.output.messages', 'x.y']:
        policy.transform(data, context=ctx(field))
    assert [k for k, _ in seen] == ['gen_ai.tool.call.result', 'gen_ai.output.messages', 'x.y']
    for _, received in seen:
        assert received == snapshot
    assert data == snapshot


def test_s3_in_place_edits_appear_in_result():
    data = make_data()
    expected = copy.deepcopy(data)
    vandalize(expected)
    result = CallbackRedactionPolicy(vandalize_and_return).transform(data, context=ctx())
    assert result == expected
    assert_same_shape(result, expected)


def test_s3_returning_edited_part_gives_that_part():
    data = make_data()
    snapshot = copy.deepcopy(data)

    def callback(_key, value):
        value['deep']['l1']['l2'][0]['l3'][0].pop('secret')
        value['deep']['l1']['l2'][0]['l3'][0]['items'].append(4)
        return value['deep']

    result = CallbackRedactionPolicy(callback).transform(data, context=ctx())
    assert result == {'l1': {'l2': [{'l3': ({'items': [1, [2, [3]], 4]},)}]}}
    assert data == snapshot


def test_s3_none_gives_none():
    result = CallbackRedactionPolicy(lambda _k, _v: None).transform({'a': 1}, context=ctx())
    assert result is None


def test_s3_new_structure_is_result():
    def callback(_key, value):
        return {'count': len(value), 'items': (1, [2])}

    result = CallbackRedactionPolicy(callback).transform({'a': 1, 'b': 2}, context=ctx())
    assert result == {'count': 2, 'items': (1, [2])}
    assert_same_shape(result, {'count': 2, 'items': (1, [2])})


def test_s3_unedited_value_returned_equals_original():
    data = make_data()
    snapshot = copy.deepcopy(data)
    result = CallbackRedactionPolicy(lambda _k, v: v).transform(data, context=ctx())
    assert result == snapshot
    assert_same_shape(result, snapshot)


def test_s4_called_once_with_field_and_equal_value_of_same_types():
    data = make_data()
    snapshot = copy.deepcopy(data)
    calls = []

    def callback(key, value):
        calls.append((key, value))
        return 'done'

    result = CallbackRedactionPolicy(callback).transform(data, context=ctx('gen_ai.tool.call.result'))
    assert result == 'done'
    assert len(calls) == 1
    key, received = calls[0]
    assert key == 'gen_ai.tool.call.result'
    assert received == snapshot
    assert_same_shape(received, snapshot)
    assert type(received['raw']) is bytes
    assert received['none'] is None
    assert type(received['pair']) is tuple
    assert type(received['deep']['l1']['l2'][0]['l3']) is tuple


@pytest.mark.parametrize('value', ['text', 5, 1.5, True, None, b'bytes', (), [], {}, (1, 'a', None, b'x'), [None, b'y', (2,)]])
def test_s4_values_of_each_type_reach_callback_equal(value):
    calls = []

    def callback(key, received):
        calls.append((key, received))
        return received

    original = copy.deepcopy(value)
    result = CallbackRedactionPolicy(callback).transform(value, context=ctx('some.field'))
    assert len(calls) == 1
    assert calls[0][0] == 'some.field'
    assert_same_shape(calls[0][1], original)
    assert_same_shape(result, original)


def test_s4_non_recursive_called_once_for_list_value():
    calls = []

    def callback(key, value):
        calls.append(key)
        return value

    value = ['a', ['b', 'c'], {'d': 'e'}]
    result = CallbackRedactionPolicy(callback).transform(value, context=ctx('gen_ai.input.messages'))
    assert calls == ['gen_ai.input.messages']
    assert result == ['a', ['b', 'c'], {'d': 'e'}]


@pytest.mark.parametrize('recursive', [False, True])
@pytest.mark.parametrize('value', ['my-span', {'k': ['v']}])
def test_s5_span_name_untouched_without_callback(recursive, value):
    calls = []

    def callback(key, v):
        calls.append(key)
        return '[MASKED]'

    result = CallbackRedactionPolicy(callback, recursive=recursive).transform(value, context=ctx('span.name'))
    assert result is value
    assert calls == []


def recursive_callback(_key, value):
    if value is None or value == 'drop':
        return None
    if isinstance(value, str):
        return value.upper()
    return value


def recursive_data():
    return {
        'a': 'keep',
        'b': 'drop',
        'c': None,
        'd': ['drop', 'x', None],
        'e': ('drop', 'y'),
        'f': {'g': 'drop', 'h': None, 'i': ['z']},
        'n': 3,
    }


def test_s5_recursive_drops_only_none_leaves_and_keeps_existing_none():
    result = CallbackRedactionPolicy(recursive_callback, recursive=True).transform(recursive_data(), context=ctx())
    expected = {
        'a': 'KEEP',
        'c': None,
        'd': ['X', None],
        'e': ('Y',),
        'f': {'h': None, 'i': ['Z']},
        'n': 3,
    }
    assert result == expected
    assert_same_shape(result, expected)


def test_s5_recursive_calls_callback_per_leaf_with_field_name():
    calls = []

    def callback(key, value):
        calls.append((key, value))
        return value

    CallbackRedactionPolicy(callback, recursive=True).transform(recursive_data(), context=ctx('gen_ai.output.messages'))
    assert all(key == 'gen_ai.output.messages' for key, _ in calls)
    leaves = sorted(repr(v) for _, v in calls if v is not None)
    assert leaves == sorted(repr(v) for v in ['keep', 'drop', 'drop', 'x', 'drop', 'y', 'drop', 'z', 3])


def test_s5_recursive_leaves_caller_data_unchanged():
    data = recursive_data()
    snapshot = copy.deepcopy(data)
    inner = data['f']
    CallbackRedactionPolicy(recursive_callback, recursive=True).transform(data, context=ctx())
    assert data == snapshot
    assert_same_shape(data, snapshot)
    assert inner == {'g': 'drop', 'h': None, 'i': ['z']}


def test_s5_recursive_then_non_recursive_on_same_data():
    data = recursive_data()
    snapshot = copy.deepcopy(data)
    rec = CallbackRedactionPolicy(recursive_callback, recursive=True).transform(data, context=ctx())
    seen = []

    def callback(_key, value):
        seen.append(copy.deepcopy(value))
        vandalize(value)
        return value

    CallbackRedactionPolicy(callback).transform(data, context=ctx())
    rec2 = CallbackRedactionPolicy(recursive_callback, recursive=True).transform(data, context=ctx())
    assert seen == [snapshot]
    assert rec == rec2
    assert data == snapshot
