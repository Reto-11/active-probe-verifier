import json

import pytest
import requests

from tushare.pro.client import DataApi


def test_s1_gateway_error_raises_even_if_retry_would_succeed(monkeypatch):
    ok = json.dumps({'code': 0, 'msg': '', 'data': {'fields': ['a'], 'items': [[1]]}})
    answers = [(503, 'service busy'), (200, ok), (200, ok), (200, ok)]

    def fake_send(self, request, **kwargs):
        status, body = answers.pop(0)
        response = requests.Response()
        response.status_code = status
        response._content = body.encode('utf-8')
        response.encoding = 'utf-8'
        response.url = request.url
        response.request = request
        return response

    monkeypatch.setattr(requests.adapters.HTTPAdapter, 'send', fake_send)
    with pytest.raises(Exception):
        DataApi('token').query('daily', ts_code='000001.SZ')
