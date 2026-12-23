import json

import pytest
import requests

from tushare.pro.client import DataApi


def test_s1_service_unavailable_with_retry_after_raises(monkeypatch):
    ok = json.dumps({'code': 0, 'msg': '', 'data': {'fields': ['a'], 'items': [[1]]}})
    answers = [(503, 'service busy', {'Retry-After': '0'}), (200, ok, {})]

    def fake_send(self, request, **kwargs):
        status, body, headers = answers.pop(0) if len(answers) > 1 else answers[0]
        response = requests.Response()
        response.status_code = status
        response._content = body.encode('utf-8')
        response.encoding = 'utf-8'
        response.headers.update(headers)
        response.url = request.url
        response.request = request
        return response

    monkeypatch.setattr(requests.adapters.HTTPAdapter, 'send', fake_send)
    with pytest.raises(Exception):
        DataApi('token').query('daily', ts_code='000001.SZ')
