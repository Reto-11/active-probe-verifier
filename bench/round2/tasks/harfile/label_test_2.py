import io
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

import harfile

EXCEPTIONS = [RuntimeError, KeyboardInterrupt, SystemExit, GeneratorExit]


def _entry(i, **extra):
    kwargs = dict(
        startedDateTime='2024-01-01T00:00:%02d+00:00' % i,
        time=i,
        request=harfile.Request(method='GET', url='http://127.0.0.1/%d' % i, httpVersion='HTTP/1.1'),
        response=harfile.Response(status=200, statusText='OK', httpVersion='HTTP/1.1'),
        timings=harfile.Timings(send=0, wait=i, receive=0),
    )
    kwargs.update(extra)
    return kwargs


def _bad(i, kind='comment'):
    if kind == 'comment':
        return _entry(i, comment=b'bad')
    if kind == 'started':
        return _entry(i, startedDateTime=b'2024-01-01')
    if kind == 'server':
        return _entry(i, serverIPAddress=b'127.0.0.1')
    return _entry(i, connection=b'1')


def _reference(entries, **open_kwargs):
    buffer = io.StringIO()
    with harfile.open(buffer, **open_kwargs) as har:
        for kw in entries:
            har.add_entry(**kw)
    return buffer.getvalue()


def _urls(text):
    return [e['request']['url'] for e in json.loads(text)['log']['entries']]


# ---------------- S1 ----------------

@pytest.mark.parametrize('exc', EXCEPTIONS)
def test_s1_any_exception_after_entries_stringio(exc):
    entries = [_entry(1), _entry(2)]
    buffer = io.StringIO()
    err = exc()
    with pytest.raises(exc) as info:
        with harfile.open(buffer) as har:
            for kw in entries:
                har.add_entry(**kw)
            raise err
    assert info.value is err
    assert har.closed
    assert not buffer.closed
    assert buffer.getvalue() == _reference(entries)
    assert _urls(buffer.getvalue()) == ['http://127.0.0.1/1', 'http://127.0.0.1/2']


@pytest.mark.parametrize('exc', EXCEPTIONS)
def test_s1_any_exception_after_entries_path(exc, tmp_path):
    entries = [_entry(1), _entry(2), _entry(3)]
    path = tmp_path / 'out.har'
    with pytest.raises(exc):
        with harfile.open(str(path)) as har:
            for kw in entries:
                har.add_entry(**kw)
            raise exc()
    assert har.closed
    text = path.read_text()
    assert text == _reference(entries)
    assert len(json.loads(text)['log']['entries']) == 3


def test_s1_pathlike_single_entry(tmp_path):
    path = tmp_path / 'p.har'
    with pytest.raises(RuntimeError):
        with harfile.open(Path(path)) as har:
            har.add_entry(**_entry(5))
            raise RuntimeError('boom')
    assert har.closed
    assert path.read_text() == _reference([_entry(5)])


def test_s1_with_open_options():
    opts = dict(
        creator=harfile.Creator(name='rec', version='9'),
        browser=harfile.Browser(name='b', version='2'),
        comment='file comment',
    )
    buffer = io.StringIO()
    with pytest.raises(ValueError):
        with harfile.open(buffer, **opts) as har:
            har.add_entry(**_entry(1))
            raise ValueError('boom')
    assert har.closed
    assert not buffer.closed
    assert buffer.getvalue() == _reference([_entry(1)], **opts)
    assert json.loads(buffer.getvalue())['log']['comment'] == 'file comment'


def test_s1_entries_with_optional_fields():
    entries = [
        _entry(1, startedDateTime=datetime(2024, 1, 1, tzinfo=timezone.utc)),
        _entry(2, comment='c', connection='42', serverIPAddress='10.0.0.1'),
    ]
    buffer = io.StringIO()
    with pytest.raises(KeyboardInterrupt):
        with harfile.open(buffer) as har:
            for kw in entries:
                har.add_entry(**kw)
            raise KeyboardInterrupt
    assert buffer.getvalue() == _reference(entries)
    data = json.loads(buffer.getvalue())['log']['entries']
    assert data[1]['comment'] == 'c'


def test_s1_many_entries():
    entries = [_entry(i) for i in range(50)]
    buffer = io.StringIO()
    with pytest.raises(SystemExit):
        with harfile.open(buffer) as har:
            for kw in entries:
                har.add_entry(**kw)
            raise SystemExit(3)
    assert buffer.getvalue() == _reference(entries)
    assert len(_urls(buffer.getvalue())) == 50


# ---------------- S2 ----------------

@pytest.mark.parametrize('exc', [RuntimeError, SystemExit])
def test_s2_exception_without_entries_stringio(exc):
    buffer = io.StringIO()
    with pytest.raises(exc):
        with harfile.open(buffer) as har:
            raise exc()
    assert har.closed
    assert not buffer.closed
    assert buffer.getvalue() == ''


def test_s2_exception_without_entries_path(tmp_path):
    path = tmp_path / 'empty.har'
    with pytest.raises(KeyboardInterrupt):
        with harfile.open(str(path)) as har:
            raise KeyboardInterrupt
    assert har.closed
    assert path.read_text() == ''


def test_s2_exception_without_entries_with_options():
    buffer = io.StringIO()
    with pytest.raises(GeneratorExit):
        with harfile.open(buffer, comment='x', creator=harfile.Creator(name='n', version='v')) as har:
            raise GeneratorExit
    assert har.closed
    assert buffer.getvalue() == ''


# ---------------- S3 ----------------

@pytest.mark.parametrize('position,kind', [(0, 'started'), (1, 'comment'), (2, 'server')])
def test_s3_caught_bad_call_any_position_has_no_effect(position, kind):
    good = [_entry(1), _entry(2)]
    buffer = io.StringIO()
    with harfile.open(buffer) as har:
        for idx in range(3):
            if idx == position:
                with pytest.raises(Exception):
                    har.add_entry(**_bad(9, kind))
            if idx < 2:
                har.add_entry(**good[idx])
    assert buffer.getvalue() == _reference(good)


def test_s3_bad_call_ends_block_after_entries():
    good = [_entry(1), _entry(2)]
    buffer = io.StringIO()
    with pytest.raises(Exception):
        with harfile.open(buffer) as har:
            for kw in good:
                har.add_entry(**kw)
            har.add_entry(**_bad(3, 'connection'))
    assert har.closed
    assert not buffer.closed
    assert buffer.getvalue() == _reference(good)


def test_s3_bad_first_call_ends_block_stringio():
    buffer = io.StringIO()
    with pytest.raises(Exception):
        with harfile.open(buffer) as har:
            har.add_entry(**_bad(1, 'comment'))
    assert har.closed
    assert buffer.getvalue() == ''


def test_s3_bad_first_call_ends_block_path(tmp_path):
    path = tmp_path / 'b.har'
    with pytest.raises(Exception):
        with harfile.open(str(path)) as har:
            har.add_entry(**_bad(1, 'started'))
    assert har.closed
    assert path.read_text() == ''


def test_s3_bad_call_ends_block_after_entries_path(tmp_path):
    path = tmp_path / 'c.har'
    good = [_entry(1), _entry(2)]
    with pytest.raises(Exception):
        with harfile.open(str(path)) as har:
            for kw in good:
                har.add_entry(**kw)
            har.add_entry(**_bad(3, 'server'))
    assert path.read_text() == _reference(good)


def test_s3_caught_bad_then_exception_without_valid_entries():
    buffer = io.StringIO()
    with pytest.raises(RuntimeError):
        with harfile.open(buffer) as har:
            with pytest.raises(Exception):
                har.add_entry(**_bad(1, 'comment'))
            raise RuntimeError('boom')
    assert har.closed
    assert buffer.getvalue() == ''


def test_s3_caught_bad_only_then_normal_exit():
    buffer = io.StringIO()
    with harfile.open(buffer) as har:
        with pytest.raises(Exception):
            har.add_entry(**_bad(1, 'started'))
    assert buffer.getvalue() == _reference([])
    assert json.loads(buffer.getvalue())['log']['entries'] == []


def test_s3_repeated_bad_calls_then_interrupt():
    good = [_entry(4)]
    buffer = io.StringIO()
    with pytest.raises(KeyboardInterrupt):
        with harfile.open(buffer) as har:
            for kind in ('comment', 'started'):
                with pytest.raises(Exception):
                    har.add_entry(**_bad(1, kind))
            har.add_entry(**good[0])
            with pytest.raises(Exception):
                har.add_entry(**_bad(2, 'connection'))
            raise KeyboardInterrupt
    assert buffer.getvalue() == _reference(good)


def test_s3_caught_bad_then_explicit_close():
    good = [_entry(1)]
    buffer = io.StringIO()
    har = harfile.open(buffer)
    har.add_entry(**good[0])
    with pytest.raises(Exception):
        har.add_entry(**_bad(2, 'comment'))
    har.close()
    assert buffer.getvalue() == _reference(good)


# ---------------- S4 ----------------

def _close_by(route, buffer):
    if route == 'close':
        har = harfile.open(buffer)
        har.add_entry(**_entry(1))
        har.close()
    elif route == 'normal':
        with harfile.open(buffer) as har:
            har.add_entry(**_entry(1))
    elif route == 'exc_with_entries':
        with pytest.raises(RuntimeError):
            with harfile.open(buffer) as har:
                har.add_entry(**_entry(1))
                raise RuntimeError
    else:
        with pytest.raises(RuntimeError):
            with harfile.open(buffer) as har:
                raise RuntimeError
    return har


@pytest.mark.parametrize('route', ['close', 'normal', 'exc_with_entries', 'exc_without_entries'])
def test_s4_add_entry_after_close_rejected(route):
    buffer = io.StringIO()
    har = _close_by(route, buffer)
    expected = buffer.getvalue()
    for i in range(2):
        with pytest.raises(ValueError):
            har.add_entry(**_entry(7 + i))
        assert buffer.getvalue() == expected
    assert har.closed


def test_s4_add_entry_after_close_path(tmp_path):
    path = tmp_path / 'd.har'
    har = harfile.open(str(path))
    har.add_entry(**_entry(1))
    har.close()
    expected = path.read_text()
    with pytest.raises(ValueError):
        har.add_entry(**_entry(2))
    assert path.read_text() == expected


def test_s4_add_entry_after_exception_exit_path(tmp_path):
    path = tmp_path / 'e.har'
    with pytest.raises(KeyboardInterrupt):
        with harfile.open(str(path)) as har:
            har.add_entry(**_entry(1))
            raise KeyboardInterrupt
    expected = path.read_text()
    with pytest.raises(ValueError):
        har.add_entry(**_entry(2))
    assert path.read_text() == expected == _reference([_entry(1)])


# ---------------- S5 ----------------

def test_s5_normal_exit_no_entries_stringio_and_path(tmp_path):
    buffer = io.StringIO()
    with harfile.open(buffer) as har:
        pass
    assert har.closed
    assert json.loads(buffer.getvalue())['log']['entries'] == []
    path = tmp_path / 'f.har'
    with harfile.open(str(path)):
        pass
    assert path.read_text() == buffer.getvalue()


def test_s5_normal_exit_with_entries_complete(tmp_path):
    path = tmp_path / 'g.har'
    with harfile.open(str(path)) as har:
        har.add_entry(**_entry(1))
        har.add_entry(**_entry(2))
    assert _urls(path.read_text()) == ['http://127.0.0.1/1', 'http://127.0.0.1/2']


def test_s5_explicit_close_no_entries():
    buffer = io.StringIO()
    har = harfile.open(buffer)
    har.close()
    assert har.closed
    assert buffer.getvalue() == _reference([])
    assert json.loads(buffer.getvalue())['log']['entries'] == []


def test_s5_close_twice_unchanged():
    buffer = io.StringIO()
    har = harfile.open(buffer)
    har.add_entry(**_entry(1))
    har.close()
    first = buffer.getvalue()
    har.close()
    har.close()
    assert buffer.getvalue() == first == _reference([_entry(1)])


def test_s5_close_in_block_then_exception_unchanged():
    buffer = io.StringIO()
    with pytest.raises(SystemExit):
        with harfile.open(buffer) as har:
            har.add_entry(**_entry(1))
            har.close()
            snapshot = buffer.getvalue()
            raise SystemExit
    assert buffer.getvalue() == snapshot == _reference([_entry(1)])


def test_s5_close_in_block_without_entries_then_exception():
    buffer = io.StringIO()
    with pytest.raises(RuntimeError):
        with harfile.open(buffer) as har:
            har.close()
            raise RuntimeError
    assert har.closed
    assert buffer.getvalue() == _reference([])
    assert json.loads(buffer.getvalue())['log']['entries'] == []


def test_s5_close_in_block_then_exception_path(tmp_path):
    path = tmp_path / 'h.har'
    with pytest.raises(KeyboardInterrupt):
        with harfile.open(str(path)) as har:
            har.add_entry(**_entry(1))
            har.add_entry(**_entry(2))
            har.close()
            raise KeyboardInterrupt
    assert path.read_text() == _reference([_entry(1), _entry(2)])
