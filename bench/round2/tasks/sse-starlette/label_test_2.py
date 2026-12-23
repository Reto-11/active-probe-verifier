import anyio
import pytest

from sse_starlette.event import JSONServerSentEvent, ServerSentEvent, ensure_bytes

try:
    from sse_starlette import EventSourceResponse
except ImportError:  # pragma: no cover
    from sse_starlette.sse import EventSourceResponse


SEPS = ['\r\n', '\n', '\r']

ROUTES = ['sse', 'json', 'dict', 'attr', 'attr_after_valid', 'event_via_ensure_bytes', 'json_attr']


def _encode_route(route, retry):
    if route == 'sse':
        return ServerSentEvent('foo', retry=retry).encode()
    if route == 'json':
        return JSONServerSentEvent({'a': 1}, retry=retry).encode()
    if route == 'dict':
        return ensure_bytes({'data': 'foo', 'retry': retry}, '\r\n')
    if route == 'attr':
        ev = ServerSentEvent('foo')
        ev.retry = retry
        return ev.encode()
    if route == 'attr_after_valid':
        ev = ServerSentEvent('foo', retry=10)
        assert ev.encode() == b'data: foo\r\nretry: 10\r\n\r\n'
        ev.retry = retry
        return ev.encode()
    if route == 'event_via_ensure_bytes':
        return ensure_bytes(ServerSentEvent('foo', retry=retry), '\n')
    if route == 'json_attr':
        ev = JSONServerSentEvent([1, 2])
        ev.retry = retry
        return ev.encode()
    raise AssertionError(route)


SCOPE = {
    'type': 'http',
    'asgi': {'version': '3.0', 'spec_version': '2.3'},
    'http_version': '1.1',
    'method': 'GET',
    'scheme': 'http',
    'path': '/',
    'raw_path': b'/',
    'root_path': '',
    'query_string': b'',
    'headers': [],
    'client': ('testclient', 50000),
    'server': ('testserver', 80),
}


def _run_response(gen_factory, **kwargs):
    messages = []

    async def main():
        resp = EventSourceResponse(gen_factory(), **kwargs)

        async def receive():
            await anyio.sleep_forever()

        async def send(message):
            messages.append(message)

        with anyio.fail_after(10):
            await resp(dict(SCOPE), receive, send)

    anyio.run(main)
    return [m.get('body', b'') for m in messages if m['type'] == 'http.response.body']


# ---------------- S1 ----------------

@pytest.mark.parametrize('route', ROUTES)
@pytest.mark.parametrize('value', [True, False])
def test_s1_bool_retry_refused_every_route(route, value):
    with pytest.raises(TypeError):
        _encode_route(route, value)


@pytest.mark.parametrize('value', [True, False])
def test_s1_bool_retry_refused_without_data(value):
    with pytest.raises(TypeError):
        ServerSentEvent(retry=value).encode()
    with pytest.raises(TypeError):
        JSONServerSentEvent(None, retry=value).encode()
    with pytest.raises(TypeError):
        ensure_bytes({'comment': 'c', 'retry': value}, '\n')


def test_s1_bool_retry_with_all_other_fields():
    with pytest.raises(TypeError):
        ServerSentEvent('x', event='e', id='1', comment='c', retry=False, sep='\n').encode()


# ---------------- S2 ----------------

@pytest.mark.parametrize('route', ROUTES)
@pytest.mark.parametrize('value', [-1, -1000, -(2 ** 40)])
def test_s2_negative_retry_refused_every_route(route, value):
    with pytest.raises(ValueError):
        _encode_route(route, value)


def test_s2_negative_retry_without_data_and_with_fields():
    with pytest.raises(ValueError):
        ServerSentEvent(retry=-1).encode()
    with pytest.raises(ValueError):
        ServerSentEvent('x', event='e', id='1', comment='c', retry=-5).encode()
    with pytest.raises(ValueError):
        ensure_bytes({'retry': -1}, '\r')


# ---------------- S3 ----------------

@pytest.mark.parametrize('value', [0, 1, 15000, 10 ** 20])
@pytest.mark.parametrize('sep', SEPS)
def test_s3_valid_retry_written_exactly(value, sep):
    expected = ('data: foo' + sep + 'retry: ' + str(value) + sep + sep).encode()
    assert ServerSentEvent('foo', retry=value, sep=sep).encode() == expected
    assert ensure_bytes({'data': 'foo', 'retry': value}, sep) == expected
    ev = ServerSentEvent('foo', sep=sep)
    ev.retry = value
    assert ev.encode() == expected


def test_s3_json_and_retry_only_and_field_order():
    assert JSONServerSentEvent({'a': 1}, retry=0, sep='\n').encode() == b'data: {"a":1}\nretry: 0\n\n'
    assert ServerSentEvent(retry=0).encode() == b'retry: 0\r\n\r\n'
    assert ServerSentEvent('x', event='e', id='1', comment='c', retry=0).encode() == (
        b': c\r\nid: 1\r\nevent: e\r\ndata: x\r\nretry: 0\r\n\r\n'
    )


def test_s3_none_means_no_retry_field():
    assert ServerSentEvent('foo', retry=None).encode() == b'data: foo\r\n\r\n'
    assert ensure_bytes({'data': 'foo', 'retry': None}, '\n') == b'data: foo\n\n'
    ev = ServerSentEvent('foo', retry=5)
    ev.retry = None
    assert ev.encode() == b'data: foo\r\n\r\n'
    assert JSONServerSentEvent('s', retry=None).encode() == b'data: "s"\r\n\r\n'


@pytest.mark.parametrize('bad,exc', [(-1, ValueError), (True, TypeError), ('5', TypeError)])
def test_s3_event_recovers_after_refused_value(bad, exc):
    ev = ServerSentEvent('foo')
    try:
        ev.retry = bad
        ev.encode()
    except exc:
        pass
    else:
        pytest.fail('invalid retry was accepted')
    ev.retry = 7
    assert ev.encode() == b'data: foo\r\nretry: 7\r\n\r\n'
    ev.retry = None
    assert ev.encode() == b'data: foo\r\n\r\n'


def test_s3_repeated_encode_and_unaffected_by_other_refusals():
    good = ServerSentEvent('foo', retry=5)
    first = good.encode()
    with pytest.raises(ValueError):
        ServerSentEvent('foo', retry=-5).encode()
    with pytest.raises(TypeError):
        ServerSentEvent('foo', retry=True).encode()
    assert good.encode() == first == b'data: foo\r\nretry: 5\r\n\r\n'
    assert ServerSentEvent('bar', retry=5).encode() == b'data: bar\r\nretry: 5\r\n\r\n'


# ---------------- S4 ----------------

@pytest.mark.parametrize('route', ROUTES)
@pytest.mark.parametrize('value', ['100', '-1', 1.5, 1.0, -1.0, b'5'])
def test_s4_non_integer_retry_refused(route, value):
    with pytest.raises(TypeError):
        _encode_route(route, value)


# ---------------- S5 ----------------

PAYLOADS = [
    b'data: token\n\n',
    b'',
    b'hello',
    b'\xff\x00\r\n\xfe',
    b'data: a\r\ndata: b\r\n\r\n',
    b'event: x\rdata: y\r\r',
    b'retry: True\n\n',
]


@pytest.mark.parametrize('payload', PAYLOADS)
@pytest.mark.parametrize('sep', SEPS)
def test_s5_bytearray_passthrough(payload, sep):
    buf = bytearray(payload)
    out = ensure_bytes(buf, sep)
    assert type(out) is bytes
    assert out == payload


def test_s5_bytearray_result_independent_of_buffer():
    buf = bytearray(b'data: one\n\n')
    out = ensure_bytes(buf, '\r\n')
    assert out is not buf
    buf.clear()
    assert out == b'data: one\n\n'
    buf.extend(b'data: two\n\n')
    out2 = ensure_bytes(buf, '\r\n')
    buf[:] = b'XXXXXXXXXXX'
    assert out == b'data: one\n\n'
    assert out2 == b'data: two\n\n'
    assert type(out2) is bytes


def test_s5_bytearray_repeated_and_large():
    big = bytearray(range(256)) * 64
    a = ensure_bytes(big, '\n')
    b = ensure_bytes(big, '\r')
    assert a == b == bytes(big)
    assert type(a) is bytes and type(b) is bytes


@pytest.mark.parametrize('sep', [None, '\n', '\r'])
def test_s5_bytearray_through_response(sep):
    frames = [b'data: token\n\n', b'\xff\x01raw', b'']

    async def gen():
        for f in frames:
            yield bytearray(f)

    kwargs = {} if sep is None else {'sep': sep}
    bodies = _run_response(gen, **kwargs)
    assert b''.join(bodies) == b''.join(frames)


def test_s5_response_bytearray_independent_of_buffer_reuse():
    buf = bytearray()

    async def gen():
        buf.extend(b'data: first\n\n')
        yield buf
        buf.clear()
        buf.extend(b'data: second\n\n')
        yield buf
        buf[:] = b'ZZZZ'

    bodies = _run_response(gen, sep='\n')
    non_empty = [b for b in bodies if len(b)]
    assert non_empty == [b'data: first\n\n', b'data: second\n\n']
    for b in non_empty:
        assert type(b) is bytes


def test_s5_response_bytearray_mixed_with_other_chunks():
    async def gen():
        yield bytearray(b': raw\n\n')
        yield {'data': 'd', 'event': 'e'}
        yield 'hello'
        yield ServerSentEvent('x', retry=0, sep='\n')
        yield b'bytes-frame'

    bodies = _run_response(gen, sep='\n')
    assert b''.join(bodies) == (
        b': raw\n\n' + b'event: e\ndata: d\n\n' + b'data: hello\n\n'
        + b'data: x\nretry: 0\n\n' + b'bytes-frame'
    )


# ---------------- S6 ----------------

@pytest.mark.parametrize('sep', SEPS)
def test_s6_bytes_and_memoryview_unchanged(sep):
    raw = b'data: a\r\n\xff\n'
    out = ensure_bytes(raw, sep)
    assert out == raw and type(out) is bytes
    out = ensure_bytes(memoryview(raw), sep)
    assert out == raw and type(out) is bytes
    out = ensure_bytes(memoryview(bytearray(raw)), sep)
    assert out == raw and type(out) is bytes
    assert ensure_bytes(b'', sep) == b''


def test_s6_strings_unchanged():
    assert ensure_bytes('hi', '\r\n') == b'data: hi\r\n\r\n'
    assert ensure_bytes('a\nb\r\nc', '\n') == b'data: a\ndata: b\ndata: c\n\n'
    assert ensure_bytes('', '\r\n') == b'data: \r\n\r\n'
    assert ensure_bytes('\u00e9', '\n') == 'data: \u00e9\n\n'.encode('utf-8')


def test_s6_dicts_unchanged():
    assert ensure_bytes({'data': 'x', 'event': 'e'}, '\n') == b'event: e\ndata: x\n\n'
    assert ensure_bytes({'data': 'x', 'id': '7', 'comment': 'c'}, '\r') == b': c\rid: 7\rdata: x\r\r'
    assert ensure_bytes({}, '\r\n') == b'\r\n'


def test_s6_event_objects_unchanged():
    assert ensure_bytes(ServerSentEvent('x', sep='\n'), '\r\n') == b'data: x\n\n'
    assert ensure_bytes(ServerSentEvent('x'), '\n') == b'data: x\r\n\r\n'
    assert ensure_bytes(JSONServerSentEvent({'k': [1, 2]}), '\n') == b'data: {"k":[1,2]}\r\n\r\n'


def test_s6_other_values_unchanged():
    assert ensure_bytes(5, '\r\n') == b'data: 5\r\n\r\n'
    assert ensure_bytes(None, '\n') == b'data: None\n\n'
    assert ensure_bytes([1, 2], '\r\n') == b'data: [1, 2]\r\n\r\n'
    assert ensure_bytes(1.5, '\n') == b'data: 1.5\n\n'


def test_s6_response_other_chunks_unchanged():
    async def gen():
        yield b'raw'
        yield memoryview(b'mv')
        yield 'a\nb'
        yield {'data': 'd'}
        yield 42

    bodies = _run_response(gen)
    assert b''.join(bodies) == (
        b'raw' + b'mv' + b'data: a\r\ndata: b\r\n\r\n' + b'data: d\r\n\r\n' + b'data: 42\r\n\r\n'
    )
