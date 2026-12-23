from types import SimpleNamespace

import pytest

from mistralai.observability.otel.redaction import CallbackRedactionPolicy

RESULT_FIELD = 'gen_ai.tool.call.result'


def run(callback, value, field=RESULT_FIELD, **options):
    policy = CallbackRedactionPolicy(callback, **options)
    return policy.transform(value, context=SimpleNamespace(field=field))


def scrub(value):
    """Edit every dict and list reachable from value in place."""
    if isinstance(value, dict):
        for item in value.values():
            scrub(item)
        value.pop('secret', None)
        value['edited'] = True
    elif isinstance(value, list):
        for item in value:
            scrub(item)
        value.append('edited')
    elif isinstance(value, tuple):
        for item in value:
            scrub(item)
    return value


def scrub_callback(_key, value):
    return scrub(value)


def assert_same(actual, expected):
    """Check equality together with the built-in type at every level."""
    assert type(actual) is type(expected)
    assert actual == expected
    if isinstance(expected, dict):
        for key in expected:
            assert_same(actual[key], expected[key])
    elif isinstance(expected, (list, tuple)):
        for left, right in zip(actual, expected):
            assert_same(left, right)


def nested():
    return {'id': 'a', 'secret': 's', 'account': {'id': 'b', 'secret': 's'}}


def messages():
    return [{'role': 'user', 'parts': [{'type': 'text', 'content': 'hi', 'secret': 's'}]}]


def mixed():
    return {'a': [({'b': [{'secret': 's'}, (1, [2, 3])]}, None)], 'raw': b'xyz'}


def deep():
    value = {'secret': 's'}
    for level in range(20):
        value = [value] if level % 2 else {'child': value}
    return value


def wide():
    return [{'id': number, 'secret': 's', 'tags': ['x']} for number in range(300)]


STRUCTURES = [
    pytest.param(lambda: {'id': 'a', 'secret': 's'}, id='flat-dict'),
    pytest.param(lambda: ['a', 'b'], id='flat-list'),
    pytest.param(nested, id='dict-in-dict'),
    pytest.param(lambda: [{'secret': 's'}, {'id': 1}], id='dict-in-list'),
    pytest.param(lambda: {'items': ['a', 'b']}, id='list-in-dict'),
    pytest.param(lambda: [['a'], ['b', ['c']]], id='list-in-list'),
    pytest.param(lambda: ({'secret': 's'}, 'x'), id='dict-in-tuple'),
    pytest.param(lambda: (['a'], ('b', ['c'])), id='list-in-tuple'),
    pytest.param(messages, id='messages'),
    pytest.param(mixed, id='mixed'),
    pytest.param(deep, id='deep'),
    pytest.param(wide, id='wide'),
]


@pytest.mark.parametrize('build', STRUCTURES)
def test_s1_in_place_edits_do_not_reach_the_caller(build):
    original = build()
    run(scrub_callback, original)
    assert_same(original, build())


@pytest.mark.parametrize(
    'field',
    ['gen_ai.input.messages', 'gen_ai.tool.call.arguments', 'custom.attribute'],
)
def test_s2_protection_holds_for_every_field(field):
    original = nested()
    run(scrub_callback, original, field=field)
    assert original == nested()


@pytest.mark.parametrize('returned', ['[MASKED]', None])
def test_s2_protection_holds_when_edited_value_is_not_returned(returned):
    def callback(_key, value):
        scrub(value)
        return returned

    original = nested()
    assert run(callback, original) == returned
    assert original == nested()


def test_s2_protection_holds_when_callback_raises():
    def callback(_key, value):
        scrub(value)
        raise RuntimeError('boom')

    original = nested()
    with pytest.raises(RuntimeError):
        run(callback, original)
    assert original == nested()


def test_s2_protection_holds_for_later_edits():
    kept = []

    def callback(_key, value):
        kept.append(value)
        return 'ok'

    original = messages()
    assert run(callback, original) == 'ok'
    scrub(kept[0])
    assert original == messages()


def test_s2_transforming_again_starts_from_the_original_data():
    policy = CallbackRedactionPolicy(scrub_callback)
    context = SimpleNamespace(field=RESULT_FIELD)
    original = mixed()
    expected = scrub(mixed())
    assert policy.transform(original, context=context) == expected
    assert policy.transform(original, context=context) == expected
    assert original == mixed()


@pytest.mark.parametrize('build', [nested, messages, mixed, deep])
def test_s3_in_place_edits_appear_in_the_result(build):
    assert_same(run(scrub_callback, build()), scrub(build()))


def test_s3_replacement_is_the_result():
    replacement = {'masked': [1, (2, 3)]}
    assert_same(run(lambda _key, _value: replacement, nested()), {'masked': [1, (2, 3)]})


def test_s3_none_gives_none():
    assert run(lambda _key, _value: None, nested()) is None


@pytest.mark.parametrize(
    'build',
    [
        pytest.param(lambda: 'text', id='str'),
        pytest.param(lambda: b'\xff\x00raw', id='bytes'),
        pytest.param(lambda: 7, id='int'),
        pytest.param(lambda: None, id='none'),
        pytest.param(lambda: ('a', ('b', 1.5)), id='tuple'),
        pytest.param(
            lambda: {'t': (1, True, None), 'b': b'\xff', 'l': [{'n': None, 'e': []}], 'd': {}},
            id='structure',
        ),
    ],
)
def test_s4_callback_receives_an_equal_value_of_the_same_types(build):
    seen = []

    def callback(_key, value):
        seen.append(value)
        return 'ok'

    assert run(callback, build()) == 'ok'
    assert len(seen) == 1
    assert_same(seen[0], build())


def test_s4_callback_is_called_once_with_field_name_and_whole_value():
    calls = []

    def callback(key, value):
        calls.append((key, value))
        return value

    assert run(callback, messages(), field='gen_ai.input.messages') == messages()
    assert calls == [('gen_ai.input.messages', messages())]


@pytest.mark.parametrize('recursive', [False, True])
def test_s5_span_name_is_untouched_and_skips_the_callback(recursive):
    calls = []

    def callback(key, value):
        calls.append((key, value))
        return 'changed'

    assert run(callback, 'chat model', field='span.name', recursive=recursive) == 'chat model'
    assert calls == []


def test_s5_recursive_mode_keeps_its_leaf_behaviour():
    keys = []

    def callback(key, value):
        keys.append(key)
        if value == 'drop':
            return None
        return value.upper() if isinstance(value, str) else value

    def build():
        return {'a': 'x', 'b': ['drop', 'y', {'c': 'drop', 'd': 'z'}], 't': ('p', 'drop'), 'n': [None]}

    original = build()
    result = run(callback, original, recursive=True)
    assert_same(result, {'a': 'X', 'b': ['Y', {'d': 'Z'}], 't': ('P',), 'n': [None]})
    assert set(keys) == {RESULT_FIELD}
    assert_same(original, build())
