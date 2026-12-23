from collections import namedtuple
from types import SimpleNamespace

from mistralai.observability.otel.redaction import CallbackRedactionPolicy

Point = namedtuple('Point', ['x', 'y'])


def test_s4_namedtuple_value_reaches_callback_equal():
    seen = []

    def callback(_key, value):
        seen.append(value)
        return 'ok'

    data = {'points': [Point(1, 2), Point(3, 4)]}
    result = CallbackRedactionPolicy(callback).transform(
        data, context=SimpleNamespace(field='gen_ai.tool.call.result')
    )
    assert result == 'ok'
    assert len(seen) == 1
    assert seen[0] == {'points': [(1, 2), (3, 4)]}
