import pytest
import requests

from tushare.pro.client import DataApi


def test_s2_very_long_body_complete_in_message(monkeypatch):
    body = 'start ' + 'x' * 100000 + ' end'

    def fake_send(self, request, **kwargs):
        response = requests.Response()
        response.status_code = 500
        response._content = body.encode('utf-8')
        response.encoding = 'utf-8'
        response.headers['Content-Type'] = 'text/html; charset=utf-8'
        response.url = request.url
        response.request = request
        return response

    monkeypatch.setattr(requests.adapters.HTTPAdapter, 'send', fake_send)
    with pytest.raises(Exception) as info:
        DataApi('token').query('daily', ts_code='000001.SZ')
    assert body in str(info.value)
