from types import SimpleNamespace

from mistralai.observability.otel.redaction import CallbackRedactionPolicy


class Payload(dict):
    pass


def test_s1_dict_subclass_contents_are_protected():
    inner = ['a']
    data = {'payload': Payload(items=inner, secret='s')}

    def callback(_key, value):
        value['payload'].pop('secret', None)
        value['payload']['items'].append('edited')
        return value

    CallbackRedactionPolicy(callback).transform(data, context=SimpleNamespace(field='gen_ai.tool.call.result'))
    assert data == {'payload': {'items': ['a'], 'secret': 's'}}
    assert inner == ['a']
