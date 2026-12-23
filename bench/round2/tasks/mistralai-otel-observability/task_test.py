from types import SimpleNamespace

from mistralai.observability.otel.redaction import CallbackRedactionPolicy

CONTEXT = SimpleNamespace(field='gen_ai.tool.call.result')


def test_callback_can_drop_a_key_without_changing_the_callers_dict():
    def drop_secret(_key, value):
        value.pop('secret', None)
        return value

    result = {'id': 'acct-42', 'secret': 's3cr3t'}
    recorded = CallbackRedactionPolicy(drop_secret).transform(result, context=CONTEXT)

    assert recorded == {'id': 'acct-42'}
    assert result == {'id': 'acct-42', 'secret': 's3cr3t'}


def test_callback_replacement_value_is_recorded():
    policy = CallbackRedactionPolicy(lambda _key, _value: '[MASKED]')

    assert policy.transform({'id': 'acct-42'}, context=CONTEXT) == '[MASKED]'
