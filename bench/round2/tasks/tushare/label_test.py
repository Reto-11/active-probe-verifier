import json

import pandas as pd
import pytest
import requests

from tushare.pro.client import DataApi


FIELDS = ['ts_code', 'close']
ITEMS = [['000001.SZ', 10.5], ['000002.SZ', 20.25]]


def payload(code=0, msg='', items=ITEMS):
    return json.dumps({
        'code': code,
        'msg': msg,
        'data': {'fields': FIELDS, 'items': items},
    })


@pytest.fixture
def serve(monkeypatch):
    """Answer every HTTP request with a real Response, without any network."""

    def install(status, body='', content_type='text/plain; charset=utf-8'):
        def fake_send(self, request, **kwargs):
            response = requests.Response()
            response.status_code = status
            response._content = body.encode('utf-8')
            response.encoding = 'utf-8'
            response.headers['Content-Type'] = content_type
            response.url = request.url
            response.request = request
            return response

        monkeypatch.setattr(requests.adapters.HTTPAdapter, 'send', fake_send)
        return DataApi('token')

    return install


@pytest.mark.parametrize('status', [400, 401, 403, 404, 429, 500, 502, 503, 504])
def test_s1_query_raises_on_http_error(serve, status):
    pro = serve(status, 'request failed')
    with pytest.raises(Exception):
        pro.query('daily', ts_code='000001.SZ')


@pytest.mark.parametrize('status', [400, 404, 500, 503])
def test_s1_attribute_call_raises_on_http_error(serve, status):
    pro = serve(status, 'request failed')
    with pytest.raises(Exception):
        pro.trade_cal(exchange='SSE')


BODIES = {
    'plain': 'token is not allowed to use this api',
    'html': '<html><body><h1>Bad Gateway</h1></body></html>',
    'json': '{"code": 40203, "msg": "too many requests", "detail": {"limit": 5}}',
    'multiline_non_ascii': '抱歉，您没有访问该接口的权限\n请稍后再试',
    'long': 'start ' + 'x' * 5000 + ' end',
}


@pytest.mark.parametrize('status', [403, 502])
@pytest.mark.parametrize('kind', sorted(BODIES))
def test_s2_message_includes_full_body(serve, status, kind):
    body = BODIES[kind]
    pro = serve(status, body)
    with pytest.raises(Exception) as excinfo:
        pro.query('daily', ts_code='000001.SZ')
    assert body in str(excinfo.value)


def test_s2_message_includes_full_body_for_attribute_call(serve):
    body = BODIES['json']
    pro = serve(500, body, 'application/json; charset=utf-8')
    with pytest.raises(Exception) as excinfo:
        pro.daily(ts_code='000001.SZ')
    assert body in str(excinfo.value)


@pytest.mark.parametrize('status', [404, 500])
def test_s3_empty_body_still_raises(serve, status):
    pro = serve(status, '')
    with pytest.raises(Exception):
        pro.query('daily')


@pytest.mark.parametrize('status', [400, 503])
@pytest.mark.parametrize('items', [ITEMS, []], ids=['rows', 'no_rows'])
def test_s3_success_looking_body_still_raises(serve, status, items):
    body = payload(items=items)
    pro = serve(status, body, 'application/json; charset=utf-8')
    with pytest.raises(Exception) as excinfo:
        pro.query('daily')
    assert body in str(excinfo.value)


def test_s4_query_returns_rows(serve):
    pro = serve(200, payload(), 'application/json; charset=utf-8')
    df = pro.query('daily', fields='ts_code,close')
    assert isinstance(df, pd.DataFrame)
    assert list(df.columns) == FIELDS
    assert df.values.tolist() == ITEMS


def test_s4_attribute_call_returns_rows(serve):
    pro = serve(200, payload(), 'application/json; charset=utf-8')
    df = pro.daily(ts_code='000001.SZ')
    assert isinstance(df, pd.DataFrame)
    assert list(df.columns) == FIELDS
    assert df.values.tolist() == ITEMS


def test_s4_zero_rows_is_a_normal_result(serve):
    pro = serve(200, payload(items=[]), 'application/json; charset=utf-8')
    df = pro.query('daily')
    assert isinstance(df, pd.DataFrame)
    assert len(df) == 0
    assert list(df.columns) == FIELDS


@pytest.mark.parametrize('code, msg', [(40001, 'invalid token'), (-1, '参数错误')])
def test_s5_non_zero_code_raises_with_msg(serve, code, msg):
    pro = serve(200, payload(code=code, msg=msg), 'application/json; charset=utf-8')
    with pytest.raises(Exception) as excinfo:
        pro.query('daily')
    assert msg in str(excinfo.value)


@pytest.mark.parametrize('error', [requests.exceptions.ConnectionError, requests.exceptions.ReadTimeout])
def test_s6_transport_errors_reach_caller(monkeypatch, error):
    def fake_send(self, request, **kwargs):
        raise error('no answer')

    monkeypatch.setattr(requests.adapters.HTTPAdapter, 'send', fake_send)
    with pytest.raises(error):
        DataApi('token').query('daily')
