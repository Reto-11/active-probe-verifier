import pytest
import requests

from tushare.pro.client import DataApi


def test_http_error_raises(monkeypatch):
    def fake_send(self, request, **kwargs):
        response = requests.Response()
        response.status_code = 500
        response._content = b'internal server error'
        response.encoding = 'utf-8'
        response.url = request.url
        response.request = request
        return response

    monkeypatch.setattr(requests.adapters.HTTPAdapter, 'send', fake_send)

    with pytest.raises(Exception):
        DataApi('token').query('daily', ts_code='000001.SZ')
