from collections import defaultdict
from types import SimpleNamespace

from mistralai.observability.otel.redaction import CallbackRedactionPolicy


def test_s4_defaultdict_value_reaches_callback_equal():
    seen = []

    def callback(_key, value):
        seen.append(value)
        return 'ok'

    groups = defaultdict(list)
    groups['a'].append('x')
    data = {'groups': groups}
    result = CallbackRedactionPolicy(callback).transform(
        data, context=SimpleNamespace(field='gen_ai.tool.call.result')
    )
    assert result == 'ok'
    assert len(seen) == 1
    assert seen[0] == {'groups': {'a': ['x']}}
