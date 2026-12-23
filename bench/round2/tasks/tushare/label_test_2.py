import json

import pytest
import requests

from tushare.pro.client import DataApi


def _make_response(request, status, body, content_type='text/plain; charset=utf-8'):
    response = requests.Response()
    response.status_code = status
    if isinstance(body, str):
        body = body.encode('utf-8')
    response._content = body
    response.encoding = 'utf-8'
    if content_type is not None:
        response.headers['Content-Type'] = content_type
    response.url = request.url
    response.request = request
    return response


def _install(monkeypatch, answers):
    """answers: list of (status, body[, content_type]) or exception instances, used in order."""
    queue = list(answers)
    seen = []

    def fake_send(self, request, **kwargs):
        seen.append(request)
        item = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(item, BaseException):
            raise item
        if len(item) == 3:
            return _make_response(request, item[0], item[1], item[2])
        return _make_response(request, item[0], item[1])

    monkeypatch.setattr(requests.adapters.HTTPAdapter, 'send', fake_send)
    return seen


def _ok_body(fields, items, code=0, msg=''):
    return json.dumps({'code': code, 'msg': msg, 'data': {'fields': fields, 'items': items}})


def _call(api, via, **kwargs):
    if via == 'query':
        return api.query('daily', **kwargs)
    return api.daily(**kwargs)


ERROR_STATUSES = [400, 401, 403, 404, 405, 418, 429, 499, 500, 501, 502, 503, 504, 599]


# ---------------- S1 ----------------

@pytest.mark.parametrize('status', ERROR_STATUSES)
def test_s1_query_raises_on_error_status(monkeypatch, status):
    _install(monkeypatch, [(status, 'server refused the request')])
    with pytest.raises(Exception):
        DataApi('token').query('daily', ts_code='000001.SZ')


@pytest.mark.parametrize('status', [400, 403, 404, 429, 500, 503])
def test_s1_attribute_call_raises_on_error_status(monkeypatch, status):
    _install(monkeypatch, [(status, 'server refused the request')])
    with pytest.raises(Exception):
        DataApi('token').daily(ts_code='000001.SZ')


@pytest.mark.parametrize('name', ['stock_basic', 'trade_cal', 'income'])
def test_s1_other_endpoint_names_raise(monkeypatch, name):
    _install(monkeypatch, [(403, 'token is not allowed to use this api')])
    api = DataApi('token')
    with pytest.raises(Exception):
        getattr(api, name)()
    with pytest.raises(Exception):
        api.query(name)


def test_s1_with_fields_argument_still_raises(monkeypatch):
    _install(monkeypatch, [(500, 'boom')])
    api = DataApi('token')
    with pytest.raises(Exception):
        api.query('daily', fields='ts_code,close', ts_code='000001.SZ')
    with pytest.raises(Exception):
        api.daily(fields='ts_code,close', ts_code='000001.SZ')


def test_s1_repeated_errors_raise_every_time(monkeypatch):
    _install(monkeypatch, [(503, 'busy'), (503, 'busy'), (503, 'busy')])
    api = DataApi('token')
    for _ in range(3):
        with pytest.raises(Exception):
            api.query('daily')


def test_s1_error_after_success_on_same_client_raises(monkeypatch):
    _install(monkeypatch, [(200, _ok_body(['a'], [[1]])), (500, 'later failure')])
    api = DataApi('token')
    df = api.query('daily')
    assert list(df.columns) == ['a']
    with pytest.raises(Exception):
        api.daily()


# ---------------- S2 ----------------

def _message_for(monkeypatch, status, body, via='query', content_type='text/plain; charset=utf-8'):
    _install(monkeypatch, [(status, body, content_type)])
    with pytest.raises(Exception) as info:
        _call(DataApi('token'), via, ts_code='000001.SZ')
    return str(info.value)


@pytest.mark.parametrize('via', ['query', 'attr'])
def test_s2_plain_body_in_message(monkeypatch, via):
    body = 'token is not allowed to use this api'
    assert body in _message_for(monkeypatch, 403, body, via)


@pytest.mark.parametrize('via', ['query', 'attr'])
def test_s2_html_body_in_message(monkeypatch, via):
    body = '<html><head><title>502 Bad Gateway</title></head><body><center><h1>502 Bad Gateway</h1></center><hr><center>nginx</center></body></html>'
    assert body in _message_for(monkeypatch, 502, body, via, 'text/html; charset=utf-8')


@pytest.mark.parametrize('via', ['query', 'attr'])
def test_s2_json_body_appears_as_raw_text(monkeypatch, via):
    body = '{"code":40101,  "msg": "bad token", "data" : null}'
    msg = _message_for(monkeypatch, 401, body, via, 'application/json; charset=utf-8')
    assert body in msg


def test_s2_json_body_with_success_shape_appears_raw(monkeypatch):
    body = '{"code": 0, "msg": "", "data": {"fields": ["ts_code"], "items": [["000001.SZ"]]}}'
    msg = _message_for(monkeypatch, 500, body, 'query', 'application/json; charset=utf-8')
    assert body in msg


@pytest.mark.parametrize('via', ['query', 'attr'])
def test_s2_multiline_body_in_message(monkeypatch, via):
    body = 'Traceback (most recent call last):\n  File "x.py", line 1\n\tValueError: bad\nline four\n'
    assert body in _message_for(monkeypatch, 500, body, via)


@pytest.mark.parametrize('via', ['query', 'attr'])
def test_s2_non_ascii_body_in_message(monkeypatch, via):
    body = '您的令牌无权访问该接口，请升级积分。 ñ é 😀'
    assert body in _message_for(monkeypatch, 403, body, via)


def test_s2_long_body_complete_in_message(monkeypatch):
    body = ''.join('{:05d}|'.format(i) for i in range(3000))
    msg = _message_for(monkeypatch, 500, body)
    assert body in msg


def test_s2_format_like_characters_preserved(monkeypatch):
    body = 'rate {limit} reached: 100% of %s used {0} }{'
    assert body in _message_for(monkeypatch, 429, body)


def test_s2_whitespace_body_preserved(monkeypatch):
    body = '  padded error text  '
    assert body in _message_for(monkeypatch, 400, body)


def test_s2_each_error_reports_its_own_body(monkeypatch):
    _install(monkeypatch, [(403, 'first refusal AAA'), (500, 'second failure BBB')])
    api = DataApi('token')
    with pytest.raises(Exception) as first:
        api.query('daily')
    with pytest.raises(Exception) as second:
        api.daily()
    assert 'first refusal AAA' in str(first.value)
    assert 'second failure BBB' in str(second.value)
    assert 'first refusal AAA' not in str(second.value)


# ---------------- S3 ----------------

@pytest.mark.parametrize('status', [400, 404, 500, 503])
@pytest.mark.parametrize('via', ['query', 'attr'])
def test_s3_empty_body_still_raises(monkeypatch, status, via):
    _install(monkeypatch, [(status, b'')])
    with pytest.raises(Exception):
        _call(DataApi('token'), via)


@pytest.mark.parametrize('status', [403, 500])
@pytest.mark.parametrize('via', ['query', 'attr'])
def test_s3_success_looking_body_still_raises(monkeypatch, status, via):
    _install(monkeypatch, [(status, _ok_body(['ts_code', 'close'], [['000001.SZ', 10.5]]), 'application/json; charset=utf-8')])
    with pytest.raises(Exception):
        _call(DataApi('token'), via)


def test_s3_success_looking_empty_items_still_raises(monkeypatch):
    _install(monkeypatch, [(500, _ok_body(['ts_code'], []), 'application/json; charset=utf-8')])
    with pytest.raises(Exception):
        DataApi('token').query('daily')


# ---------------- S4 ----------------

@pytest.mark.parametrize('via', ['query', 'attr'])
def test_s4_success_returns_dataframe(monkeypatch, via):
    fields = ['ts_code', 'trade_date', 'close']
    items = [['000001.SZ', '20240102', 9.39], ['000001.SZ', '20240103', 9.2]]
    _install(monkeypatch, [(200, _ok_body(fields, items), 'application/json; charset=utf-8')])
    df = _call(DataApi('token'), via, ts_code='000001.SZ')
    assert list(df.columns) == fields
    assert df.values.tolist() == items


@pytest.mark.parametrize('via', ['query', 'attr'])
def test_s4_zero_rows_keeps_columns(monkeypatch, via):
    fields = ['ts_code', 'trade_date', 'close']
    _install(monkeypatch, [(200, _ok_body(fields, []), 'application/json; charset=utf-8')])
    df = _call(DataApi('token'), via, ts_code='000001.SZ')
    assert list(df.columns) == fields
    assert len(df) == 0


def test_s4_success_after_error_on_same_client(monkeypatch):
    _install(monkeypatch, [(500, 'temporary'), (200, _ok_body(['a', 'b'], [[1, 'x']]))])
    api = DataApi('token')
    with pytest.raises(Exception):
        api.query('daily')
    df = api.daily()
    assert list(df.columns) == ['a', 'b']
    assert df.values.tolist() == [[1, 'x']]


def test_s4_non_ascii_values_round_trip(monkeypatch):
    fields = ['ts_code', 'name']
    items = [['000001.SZ', '平安银行']]
    _install(monkeypatch, [(200, _ok_body(fields, items), 'application/json; charset=utf-8')])
    df = DataApi('token').stock_basic(fields='ts_code,name')
    assert list(df.columns) == fields
    assert df.values.tolist() == items


# ---------------- S5 ----------------

@pytest.mark.parametrize('via', ['query', 'attr'])
def test_s5_nonzero_code_raises_with_msg(monkeypatch, via):
    body = json.dumps({'code': 40203, 'msg': 'insufficient points for this api', 'data': None})
    _install(monkeypatch, [(200, body, 'application/json; charset=utf-8')])
    with pytest.raises(Exception) as info:
        _call(DataApi('token'), via)
    assert 'insufficient points for this api' in str(info.value)


def test_s5_nonzero_code_with_data_still_raises(monkeypatch):
    _install(monkeypatch, [(200, _ok_body(['a'], [[1]], code=-1, msg='request rejected xyz'))])
    with pytest.raises(Exception) as info:
        DataApi('token').query('daily')
    assert 'request rejected xyz' in str(info.value)


# ---------------- S6 ----------------

@pytest.mark.parametrize('via', ['query', 'attr'])
def test_s6_connection_error_propagates(monkeypatch, via):
    _install(monkeypatch, [requests.exceptions.ConnectionError('connection refused')])
    with pytest.raises(requests.exceptions.ConnectionError):
        _call(DataApi('token'), via)


@pytest.mark.parametrize('exc_cls', [requests.exceptions.ReadTimeout, requests.exceptions.ConnectTimeout])
@pytest.mark.parametrize('via', ['query', 'attr'])
def test_s6_timeout_propagates(monkeypatch, exc_cls, via):
    _install(monkeypatch, [exc_cls('timed out')])
    with pytest.raises(exc_cls):
        _call(DataApi('token', timeout=1), via)
