from collections import Counter
from types import SimpleNamespace

from mistralai.observability.otel.redaction import CallbackRedactionPolicy


def test_s4_counter_value_reaches_callback_equal():
    seen = []

    def callback(_key, value):
        seen.append(value)
        return 'ok'

    data = {'token_counts': Counter({'input': 12, 'output': 3})}
    result = CallbackRedactionPolicy(callback).transform(
        data, context=SimpleNamespace(field='gen_ai.tool.call.result')
    )
    assert result == 'ok'
    assert len(seen) == 1
    assert seen[0] == {'token_counts': {'input': 12, 'output': 3}}
