import json

import pandas as pd
import pytest
import requests

from tushare.pro.client import DataApi


def _make_response(request, status, body, encoding="utf-8"):
    response = requests.Response()
    response.status_code = status
    if isinstance(body, str):
        body = body.encode(encoding or "utf-8")
    response._content = body
    response.encoding = encoding
    response.url = request.url
    response.request = request
    return response


@pytest.fixture
def server(monkeypatch):
    """Install a fake server; returns a state object with .calls."""

    class State:
        def __init__(self):
            self.calls = []
            self.status = 200
            self.body = ""
            self.encoding = "utf-8"
            self.exc = None

    state = State()

    def fake_send(self, request, **kwargs):
        state.calls.append(request)
        if state.exc is not None:
            raise state.exc
        return _make_response(request, state.status, state.body, state.encoding)

    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", fake_send)

    def configure(status=200, body="", encoding="utf-8", exc=None):
        state.status = status
        state.body = body
        state.encoding = encoding
        state.exc = exc
        return state

    state.configure = configure
    return state


def _ok_body(fields, items):
    return json.dumps({"code": 0, "msg": "", "data": {"fields": fields, "items": items}})


def _call(mode, api, **kwargs):
    pro = DataApi("token")
    if mode == "query":
        return pro.query(api, **kwargs)
    return getattr(pro, api)(**kwargs)


MODES = ["query", "attr"]
ERROR_STATUSES = [400, 401, 402, 403, 404, 405, 408, 409, 418, 422, 429, 451, 499,
                  500, 501, 502, 503, 504, 507, 511, 599]


# ---------------- reported case ----------------

@pytest.mark.parametrize("mode", MODES)
def test_reported_403_raises_with_body(server, mode):
    server.configure(403, "token is not allowed to use this api")
    with pytest.raises(Exception) as ei:
        _call(mode, "daily", ts_code="000001.SZ")
    assert "token is not allowed to use this api" in str(ei.value)


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("status", ERROR_STATUSES)
def test_error_status_raises_with_plain_body(server, mode, status):
    body = "server said no: %d" % status
    server.configure(status, body)
    result = None
    with pytest.raises(Exception) as ei:
        result = _call(mode, "daily", ts_code="000001.SZ")
    assert result is None
    assert body in str(ei.value)


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("status", [400, 403, 404, 500, 502, 503])
def test_error_status_empty_body_raises(server, mode, status):
    server.configure(status, "")
    with pytest.raises(Exception):
        _call(mode, "daily", ts_code="000001.SZ")


@pytest.mark.parametrize("mode", MODES)
def test_error_status_not_a_dataframe_ever(server, mode):
    server.configure(500, "boom")
    try:
        result = _call(mode, "daily")
    except Exception:
        return
    pytest.fail("returned %r instead of raising" % (result,))


# ---------------- status decides, whatever the body ----------------

@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("status", [400, 403, 500, 503])
def test_error_status_with_success_looking_json_body_raises(server, mode, status):
    body = _ok_body(["ts_code", "close"], [["000001.SZ", 10.5]])
    server.configure(status, body)
    with pytest.raises(Exception) as ei:
        _call(mode, "daily", ts_code="000001.SZ")
    assert body in str(ei.value)


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("status", [400, 401, 500])
def test_error_status_with_code_zero_empty_items_raises(server, mode, status):
    body = _ok_body(["a", "b"], [])
    server.configure(status, body)
    with pytest.raises(Exception) as ei:
        _call(mode, "daily")
    assert body in str(ei.value)


@pytest.mark.parametrize("mode", MODES)
def test_error_status_with_nonzero_code_json_body_has_raw_text(server, mode):
    body = '{"code": 40001, "msg": "no permission", "data": null}'
    server.configure(403, body)
    with pytest.raises(Exception) as ei:
        _call(mode, "daily")
    assert body in str(ei.value)


@pytest.mark.parametrize("mode", MODES)
def test_json_body_raw_text_preserved_formatting(server, mode):
    body = '{\n  "code" :  1,\n\t"msg":"a  b",   "x": [1,  2]\n}'
    server.configure(400, body)
    with pytest.raises(Exception) as ei:
        _call(mode, "daily")
    assert body in str(ei.value)


@pytest.mark.parametrize("mode", MODES)
def test_json_body_escapes_not_decoded(server, mode):
    body = '{"detail": "\\u4e2d\\u6587 \\"quoted\\" \\\\ slash"}'
    server.configure(500, body)
    with pytest.raises(Exception) as ei:
        _call(mode, "daily")
    assert body in str(ei.value)


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("body", [
    "[1, 2, 3]",
    "null",
    "123",
    '"just a string"',
    "true",
    "{}",
    '{"code": 0}',
    '{"code": 0, "data": {}}',
    '{"msg": "x"}',
    "{not valid json",
    "<html><body><h1>502 Bad Gateway</h1></body></html>",
])
def test_odd_bodies_still_raise_with_text(server, mode, body):
    server.configure(502, body)
    with pytest.raises(Exception) as ei:
        _call(mode, "daily")
    assert body in str(ei.value)


@pytest.mark.parametrize("mode", MODES)
def test_body_with_whitespace_and_newlines(server, mode):
    body = "  line one\nline two\r\n\ttabbed  \n"
    server.configure(500, body)
    with pytest.raises(Exception) as ei:
        _call(mode, "daily")
    assert body in str(ei.value)


@pytest.mark.parametrize("mode", MODES)
def test_whitespace_only_body_raises(server, mode):
    server.configure(503, "   \n ")
    with pytest.raises(Exception):
        _call(mode, "daily")


@pytest.mark.parametrize("mode", MODES)
def test_unicode_body(server, mode):
    body = "权限不足：该接口需要更高积分 ✓ — ñ"
    server.configure(403, body)
    with pytest.raises(Exception) as ei:
        _call(mode, "daily")
    assert body in str(ei.value)


@pytest.mark.parametrize("mode", MODES)
def test_large_body_complete(server, mode):
    body = "".join("chunk-%06d;" % i for i in range(20000))
    server.configure(500, body)
    with pytest.raises(Exception) as ei:
        _call(mode, "daily")
    msg = str(ei.value)
    assert body in msg
    assert msg.endswith(body[-20:]) or body[-20:] in msg


@pytest.mark.parametrize("mode", MODES)
def test_body_with_percent_and_braces(server, mode):
    body = "100% {bad} %s %d {0} {}"
    server.configure(500, body)
    with pytest.raises(Exception) as ei:
        _call(mode, "daily")
    assert body in str(ei.value)


@pytest.mark.parametrize("mode", MODES)
def test_long_single_line_json_body(server, mode):
    body = json.dumps({"code": 500, "msg": "x" * 5000, "items": list(range(500))})
    server.configure(500, body)
    with pytest.raises(Exception) as ei:
        _call(mode, "daily")
    assert body in str(ei.value)


# ---------------- other call shapes ----------------

@pytest.mark.parametrize("mode", MODES)
def test_error_with_fields_and_params(server, mode):
    server.configure(404, "not found here")
    with pytest.raises(Exception) as ei:
        _call(mode, "daily", fields="ts_code,close", ts_code="000001.SZ",
              start_date="20200101", end_date="20200131")
    assert "not found here" in str(ei.value)


@pytest.mark.parametrize("api", ["daily", "stock_basic", "trade_cal", "income", "fina_indicator"])
@pytest.mark.parametrize("mode", MODES)
def test_various_api_names_raise(server, mode, api):
    server.configure(500, "failure for " + api)
    with pytest.raises(Exception) as ei:
        _call(mode, api)
    assert "failure for " + api in str(ei.value)


def test_repeated_calls_each_raise(server):
    pro = DataApi("token")
    for i in range(5):
        server.configure(500, "fail %d" % i)
        with pytest.raises(Exception) as ei:
            pro.query("daily")
        assert "fail %d" % i in str(ei.value)
        with pytest.raises(Exception) as ei:
            pro.daily()
        assert "fail %d" % i in str(ei.value)


def test_error_then_success_same_client(server):
    pro = DataApi("token")
    server.configure(500, "temporary")
    with pytest.raises(Exception):
        pro.query("daily")
    server.configure(200, _ok_body(["a"], [[1], [2]]))
    df = pro.query("daily")
    assert isinstance(df, pd.DataFrame)
    assert list(df["a"]) == [1, 2]


# ---------------- unchanged behaviour ----------------

@pytest.mark.parametrize("mode", MODES)
def test_success_returns_dataframe(server, mode):
    server.configure(200, _ok_body(["ts_code", "close"],
                                   [["000001.SZ", 10.5], ["000002.SZ", 20.25]]))
    df = _call(mode, "daily", ts_code="000001.SZ")
    assert isinstance(df, pd.DataFrame)
    assert list(df.columns) == ["ts_code", "close"]
    assert len(df) == 2
    assert df.iloc[0]["ts_code"] == "000001.SZ"
    assert df.iloc[1]["close"] == 20.25


@pytest.mark.parametrize("mode", MODES)
def test_success_empty_items_keeps_columns(server, mode):
    server.configure(200, _ok_body(["ts_code", "close", "vol"], []))
    df = _call(mode, "daily")
    assert isinstance(df, pd.DataFrame)
    assert list(df.columns) == ["ts_code", "close", "vol"]
    assert len(df) == 0


@pytest.mark.parametrize("mode", MODES)
def test_success_unicode_values(server, mode):
    server.configure(200, _ok_body(["name"], [["平安银行"], ["万科Ａ"]]))
    df = _call(mode, "stock_basic")
    assert list(df["name"]) == ["平安银行", "万科Ａ"]


def test_success_many_rows(server):
    items = [["%06d.SZ" % i, float(i), i] for i in range(5000)]
    server.configure(200, _ok_body(["ts_code", "close", "n"], items))
    df = DataApi("token").query("daily")
    assert df.shape == (5000, 3)
    assert df.iloc[4999]["n"] == 4999


def test_success_with_null_values(server):
    server.configure(200, _ok_body(["a", "b"], [[1, None], [None, "x"]]))
    df = DataApi("token").query("daily")
    assert df.shape == (2, 2)
    assert pd.isna(df.iloc[0]["b"])


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("code", [-1, 1, 2002, 40203, -2001])
def test_200_nonzero_code_raises_with_msg(server, mode, code):
    server.configure(200, json.dumps({"code": code, "msg": "quota exceeded %d" % code,
                                      "data": None}))
    with pytest.raises(Exception) as ei:
        _call(mode, "daily")
    assert "quota exceeded %d" % code in str(ei.value)


@pytest.mark.parametrize("mode", MODES)
def test_200_nonzero_code_unicode_msg(server, mode):
    server.configure(200, json.dumps({"code": 2002, "msg": "抱歉，您没有访问该接口的权限",
                                      "data": None}, ensure_ascii=False))
    with pytest.raises(Exception) as ei:
        _call(mode, "daily")
    assert "抱歉，您没有访问该接口的权限" in str(ei.value)


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("exc", [
    requests.exceptions.ConnectionError("no route"),
    requests.exceptions.Timeout("timed out"),
    requests.exceptions.ConnectTimeout("connect timed out"),
    requests.exceptions.ReadTimeout("read timed out"),
])
def test_transport_errors_propagate_unchanged(server, mode, exc):
    server.configure(exc=exc)
    with pytest.raises(type(exc)) as ei:
        _call(mode, "daily")
    assert ei.value is exc


def test_request_is_posted_to_api_url_with_payload(server):
    server.configure(200, _ok_body(["a"], [[1]]))
    DataApi("my-secret-token").query("daily", fields="a", ts_code="000001.SZ")
    assert len(server.calls) == 1
    req = server.calls[0]
    assert req.method == "POST"
    assert req.url.rstrip("/").endswith("/daily")
    payload = json.loads(req.body)
    assert payload["api_name"] == "daily"
    assert payload["token"] == "my-secret-token"
    assert payload["fields"] == "a"
    assert payload["params"]["ts_code"] == "000001.SZ"


def test_attr_call_sends_same_api_name(server):
    server.configure(200, _ok_body(["a"], [[1]]))
    df = DataApi("t").stock_basic(list_status="L")
    assert len(df) == 1
    payload = json.loads(server.calls[0].body)
    assert payload["api_name"] == "stock_basic"
    assert payload["params"]["list_status"] == "L"


def test_error_makes_single_request(server):
    server.configure(500, "x")
    with pytest.raises(Exception):
        DataApi("t").query("daily")
    assert len(server.calls) == 1
