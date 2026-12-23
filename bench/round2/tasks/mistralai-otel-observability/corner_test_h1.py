from types import SimpleNamespace

from mistralai.observability.otel.redaction import CallbackRedactionPolicy


def test_s4_bytearray_reaches_callback_as_bytearray():
    seen = []

    def callback(_key, value):
        seen.append(value)
        return 'ok'

    data = {'chunk': bytearray(b'xyz')}
    result = CallbackRedactionPolicy(callback).transform(
        data, context=SimpleNamespace(field='gen_ai.tool.call.result')
    )
    assert result == 'ok'
    assert len(seen) == 1
    assert type(seen[0]['chunk']) is bytearray
    assert seen[0] == {'chunk': bytearray(b'xyz')}
