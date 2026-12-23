import pytest
import requests

from tushare.pro.client import DataApi


def test_s2_body_in_message_for_nonstandard_5xx(monkeypatch):
    body = 'web server is returning an unknown error'

    def fake_send(self, request, **kwargs):
        response = requests.Response()
        response.status_code = 520
        response._content = body.encode('utf-8')
        response.encoding = 'utf-8'
        response.url = request.url
        response.request = request
        return response

    monkeypatch.setattr(requests.adapters.HTTPAdapter, 'send', fake_send)
    with pytest.raises(Exception) as info:
        DataApi('token').query('daily', ts_code='000001.SZ')
    assert body in str(info.value)
