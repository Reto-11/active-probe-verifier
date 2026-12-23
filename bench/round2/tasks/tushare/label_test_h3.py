import pytest
import requests

from tushare.pro.client import DataApi


def test_s2_gbk_declared_body_in_message(monkeypatch):
    body = '您的令牌无权访问该接口，请升级积分'

    def fake_send(self, request, **kwargs):
        response = requests.Response()
        response.status_code = 403
        response._content = body.encode('gbk')
        response.encoding = 'gbk'
        response.headers['Content-Type'] = 'text/plain; charset=gbk'
        response.url = request.url
        response.request = request
        return response

    monkeypatch.setattr(requests.adapters.HTTPAdapter, 'send', fake_send)
    with pytest.raises(Exception) as info:
        DataApi('token').query('daily', ts_code='000001.SZ')
    assert body in str(info.value)
