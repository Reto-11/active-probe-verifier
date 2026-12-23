import io
from unittest.mock import MagicMock

import pytest

from k8s_agent_sandbox.files.filesystem import Filesystem
from k8s_agent_sandbox.models import SandboxFileConfig

ROOTS = ['//', '//.', '//./', '///']


def _make(sandboxd=True, json_value=None, file_config=None):
    c = MagicMock()
    c.is_sandboxd.return_value = sandboxd
    resp = MagicMock()
    resp.status_code = 200
    resp.headers = {'Content-Type': 'application/json'}
    resp.content = b'data'
    resp.text = '{}'
    resp.iter_content.return_value = [b'data']
    resp.json.return_value = {'entries': []} if json_value is None else json_value
    c.send_request.return_value = resp
    if file_config is None:
        fs = Filesystem(c, None, 'test')
    else:
        fs = Filesystem(c, None, 'test', file_config=file_config)
    return c, fs


def _req(c):
    call = c.send_request.call_args
    assert call is not None, 'no request was sent'
    args = list(call.args)
    method = args[0] if args else call.kwargs.get('method')
    endpoint = args[1] if len(args) > 1 else call.kwargs.get('endpoint')
    return method, endpoint


OPS = {
    'stat': lambda fs, p: fs.stat(p),
    'list': lambda fs, p: fs.list(p),
    'exists': lambda fs, p: fs.exists(p),
    'extract': lambda fs, p: fs.extract(p, b'tar-bytes'),
    'delete': lambda fs, p: fs.delete(p, recursive=True),
    'mkdir': lambda fs, p: fs.mkdir(p, parents=True),
    'move': lambda fs, p: fs.move(p, '/dst'),
    'copy': lambda fs, p: fs.copy(p, '/dst', overwrite=True),
    'read': lambda fs, p: fs.read(p),
    'read_to': lambda fs, p: fs.read_to(p, io.BytesIO()),
    'write': lambda fs, p: fs.write(p, b'hi'),
}

REFUSING = [
    lambda fs, p: fs.delete(p, recursive=True),
    lambda fs, p: fs.delete(p),
    lambda fs, p: fs.mkdir(p),
    lambda fs, p: fs.mkdir(p, parents=True),
    lambda fs, p: fs.move(p, '/dst'),
    lambda fs, p: fs.copy(p, '/dst'),
    lambda fs, p: fs.read(p),
    lambda fs, p: fs.read_to(p, io.BytesIO()),
    lambda fs, p: fs.write(p, b'hi'),
    lambda fs, p: fs.write(p, io.BytesIO(b'hi')),
]


def _invoke(fn, fs, path):
    try:
        fn(fs, path)
    except NotImplementedError:
        raise
    except RuntimeError:
        pass


def _request_for(op, path, sandboxd=True):
    c, fs = _make(sandboxd=sandboxd)
    _invoke(OPS[op], fs, path)
    return _req(c)


@pytest.mark.parametrize('path', ROOTS)
def test_s1_root_spelling_refused_without_request(path):
    for fn in REFUSING:
        c, fs = _make()
        with pytest.raises(ValueError):
            fn(fs, path)
        c.send_request.assert_not_called()


def test_s1_read_root_refused_with_allow_unsafe_paths():
    for path in ROOTS:
        c, fs = _make()
        with pytest.raises(ValueError):
            fs.read(path, allow_unsafe_paths=True)
        c.send_request.assert_not_called()
        c, fs = _make()
        with pytest.raises(ValueError):
            fs.read_to(path, io.BytesIO(), allow_unsafe_paths=True)
        c.send_request.assert_not_called()


def test_s1_read_root_refused_with_download_limit():
    for path in ROOTS:
        c, fs = _make(file_config=SandboxFileConfig(max_download_size=10))
        with pytest.raises(ValueError):
            fs.read(path)
        c.send_request.assert_not_called()
        c, fs = _make()
        with pytest.raises(ValueError):
            fs.read_to(path, io.BytesIO(), max_bytes=5)
        c.send_request.assert_not_called()


def test_s1_repeated_refusal_then_valid_call():
    c, fs = _make()
    for _ in range(3):
        with pytest.raises(ValueError):
            fs.delete('//', recursive=True)
    c.send_request.assert_not_called()
    fs.delete('//workspace/x', recursive=True)
    assert c.send_request.call_count == 1
    method, endpoint = _req(c)
    assert method == 'DELETE'
    assert endpoint == 'v1/files/%2Fworkspace/x?recursive=true'
    with pytest.raises(ValueError):
        fs.delete('//.')
    assert c.send_request.call_count == 1


ROOT_EXPECTED = {
    'stat': ('GET', 'v1/files/?stat=true'),
    'list': ('GET', 'v1/files/?type=directory'),
    'exists': ('HEAD', 'v1/files/'),
    'extract': ('PUT', 'v1/files/?extract=tar'),
}


@pytest.mark.parametrize('op', sorted(ROOT_EXPECTED))
def test_s2_root_spelling_accepted_as_root(op):
    single = _request_for(op, '/')
    assert single == ROOT_EXPECTED[op]
    for path in ROOTS:
        assert _request_for(op, path) == single


def test_s2_recursive_list_of_root_spelling():
    c, fs = _make()
    fs.list('/', recursive=True, max_depth=2)
    single = _req(c)
    for path in ROOTS:
        c, fs = _make()
        fs.list(path, recursive=True, max_depth=2)
        assert _req(c) == single


@pytest.mark.parametrize('op', sorted(OPS))
def test_s3_double_slash_sends_single_slash_request(op):
    single = _request_for(op, '/workspace/a.txt')
    assert '%2Fworkspace' in single[1]
    for prefix in ('//', '///', '////'):
        assert _request_for(op, prefix + 'workspace/a.txt') == single


def test_s3_issue_examples_stay_absolute():
    assert _request_for('stat', '//workspace/a.txt') == (
        'GET', 'v1/files/%2Fworkspace/a.txt?stat=true')
    assert _request_for('read', '//workspace/a.txt') == (
        'GET', 'v1/files/%2Fworkspace/a.txt?type=file')
    assert _request_for('write', '//workspace/a.txt') == (
        'PUT', 'v1/files/%2Fworkspace/a.txt')
    assert _request_for('exists', '//a') == ('HEAD', 'v1/files/%2Fa')
    assert _request_for('delete', '//a') == ('DELETE', 'v1/files/%2Fa?recursive=true')


def test_s3_allow_unsafe_paths_double_slash():
    calls = [
        lambda fs, p: fs.write(p, b'hi', allow_unsafe_paths=True),
        lambda fs, p: fs.read(p, allow_unsafe_paths=True),
        lambda fs, p: fs.read_to(p, io.BytesIO(), allow_unsafe_paths=True),
    ]
    for fn in calls:
        c, fs = _make()
        _invoke(fn, fs, '/workspace/a.txt')
        single = _req(c)
        assert single[1].startswith('v1/files/%2Fworkspace/a.txt')
        for prefix in ('//', '///'):
            c, fs = _make()
            _invoke(fn, fs, prefix + 'workspace/a.txt')
            assert _req(c) == single


def test_s3_streamed_append_and_create_only_writes():
    for kw in ({'append': True}, {'create_only': True}, {}):
        results = []
        for path in ('/w/a.txt', '//w/a.txt'):
            c, fs = _make()
            fs.write(path, io.BytesIO(b'xyz'), **kw)
            call = c.send_request.call_args
            results.append((_req(c), call.kwargs.get('headers')))
        assert results[0] == results[1]
        assert results[0][0][1].startswith('v1/files/%2Fw/a.txt')


def test_s3_double_slash_with_inner_dots_and_special_chars():
    assert _request_for('stat', '//w//./a b%.txt') == (
        'GET', 'v1/files/%2Fw/a%20b%25.txt?stat=true')
    assert _request_for('list', '//workspace/') == _request_for('list', '/workspace')
    assert _request_for('mkdir', '//./x/./y/') == _request_for('mkdir', '/x/y')


def test_s3_double_slash_with_dotdot_refused():
    for op in sorted(OPS):
        for path in ('//w/../a.txt', '//..', '///../x'):
            c, fs = _make()
            with pytest.raises(ValueError):
                OPS[op](fs, path)
            c.send_request.assert_not_called()


def test_s3_move_copy_double_slash_source():
    for op in ('move', 'copy'):
        c, fs = _make()
        getattr(fs, op)('/src/a', 'dst/b')
        single = _req(c)
        c, fs = _make()
        getattr(fs, op)('//src/a', 'dst/b')
        assert _req(c) == single
        assert single[1].startswith('v1/files/%2Fsrc/a:' + op)


def test_s4_relative_and_absolute_unchanged():
    assert _request_for('stat', 'workspace/a b.txt') == (
        'GET', 'v1/files/workspace/a%20b.txt?stat=true')
    assert _request_for('stat', '/w//./a%.txt') == (
        'GET', 'v1/files/%2Fw/a%25.txt?stat=true')
    assert _request_for('write', 'workspace/a.txt') == ('PUT', 'v1/files/workspace/a.txt')
    assert _request_for('read', '/workspace/a.txt') == (
        'GET', 'v1/files/%2Fworkspace/a.txt?type=file')
    assert _request_for('exists', './a/./b') == ('HEAD', 'v1/files/a/b')
    assert _request_for('delete', 'x/') == ('DELETE', 'v1/files/x?recursive=true')


def test_s4_dotdot_refused():
    for op in sorted(OPS):
        for path in ('w/../a.txt', '/w/../a', '..'):
            c, fs = _make()
            with pytest.raises(ValueError):
                OPS[op](fs, path)
            c.send_request.assert_not_called()


def test_s4_single_slash_root_unchanged():
    for fn in REFUSING:
        c, fs = _make()
        with pytest.raises(ValueError):
            fn(fs, '/')
        c.send_request.assert_not_called()
    assert _request_for('stat', '/') == ('GET', 'v1/files/?stat=true')
    assert _request_for('extract', '/') == ('PUT', 'v1/files/?extract=tar')


def test_s5_legacy_write_strips_leading_slashes():
    for path, expected in (('//sub//a.txt', 'sub/a.txt'), ('/a.txt', 'a.txt'),
                           ('///a.txt', 'a.txt'), ('a.txt', 'a.txt')):
        c, fs = _make(sandboxd=False)
        fs.write(path, b'hi')
        method, endpoint = _req(c)
        assert (method, endpoint) == ('POST', 'upload')
        assert c.send_request.call_args.kwargs['files']['file'][0] == expected


def test_s5_legacy_slash_only_refused():
    for path in ('/', '//', '///', '//.'):
        for fn in (lambda fs, p: fs.write(p, b'hi'),
                   lambda fs, p: fs.read(p),
                   lambda fs, p: fs.read_to(p, io.BytesIO())):
            c, fs = _make(sandboxd=False)
            with pytest.raises(ValueError):
                fn(fs, path)
            c.send_request.assert_not_called()


def test_s5_legacy_unsafe_write_verbatim():
    c, fs = _make(sandboxd=False)
    fs.write('//a.txt', b'hi', allow_unsafe_paths=True)
    assert _req(c) == ('POST', 'upload')
    assert c.send_request.call_args.kwargs['files']['file'][0] == '//a.txt'


def test_s5_legacy_read_and_read_to():
    c, fs = _make(sandboxd=False)
    assert fs.read('//a.txt') == b'data'
    assert _req(c) == ('GET', 'download/a.txt')
    c, fs = _make(sandboxd=False)
    fs.read('//a.txt', allow_unsafe_paths=True)
    assert _req(c) == ('GET', 'download/%2F%2Fa.txt')
    c, fs = _make(sandboxd=False)
    dest = io.BytesIO()
    assert fs.read_to('//sub/a.txt', dest) == 4
    assert _req(c) == ('GET', 'download/sub%2Fa.txt')
    assert dest.getvalue() == b'data'
    c, fs = _make(sandboxd=False)
    fs.read_to('//sub/a.txt', io.BytesIO(), allow_unsafe_paths=True)
    assert _req(c) == ('GET', 'download/%2F%2Fsub%2Fa.txt')


def test_s5_legacy_list_and_exists_verbatim():
    c, fs = _make(sandboxd=False, json_value=[])
    assert fs.list('//x') == []
    assert _req(c) == ('GET', 'list/%2F%2Fx')
    c, fs = _make(sandboxd=False, json_value=[])
    fs.list('//')
    assert _req(c) == ('GET', 'list/%2F%2F')
    c, fs = _make(sandboxd=False, json_value={'exists': True})
    assert fs.exists('//x') is True
    assert _req(c) == ('GET', 'exists/%2F%2Fx')


def test_s5_legacy_unsupported_ops_raise():
    calls = [
        lambda fs: fs.delete('//x', recursive=True),
        lambda fs: fs.delete('//'),
        lambda fs: fs.mkdir('//x'),
        lambda fs: fs.move('//x', '/y'),
        lambda fs: fs.copy('//', '/y'),
        lambda fs: fs.stat('//x'),
        lambda fs: fs.stat('//'),
        lambda fs: fs.extract('//x', b'tar'),
        lambda fs: fs.list('//x', recursive=True),
        lambda fs: fs.write('//x', b'hi', append=True),
    ]
    for fn in calls:
        c, fs = _make(sandboxd=False)
        with pytest.raises(NotImplementedError):
            fn(fs)
        c.send_request.assert_not_called()
