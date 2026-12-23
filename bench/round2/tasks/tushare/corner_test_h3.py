import pytest
import requests

from tushare.pro.client import DataApi


def test_s2_latin1_declared_body_in_message(monkeypatch):
    body = 'Zugriff verweigert f\u00fcr dieses Konto'

    def fake_send(self, request, **kwargs):
        response = requests.Response()
        response.status_code = 403
        response._content = body.encode('iso-8859-1')
        response.encoding = 'iso-8859-1'
        response.headers['Content-Type'] = 'text/plain; charset=iso-8859-1'
        response.url = request.url
        response.request = request
        return response

    monkeypatch.setattr(requests.adapters.HTTPAdapter, 'send', fake_send)
    with pytest.raises(Exception) as info:
        DataApi('token').query('daily', ts_code='000001.SZ')
    assert body in str(info.value)
