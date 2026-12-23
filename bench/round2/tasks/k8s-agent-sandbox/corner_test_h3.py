import pytest

from k8s_agent_sandbox.files.filesystem import Filesystem


class _Sent(Exception):
    pass


class _Conn:
    def __init__(self):
        self.requests = []

    def is_sandboxd(self):
        return True

    def send_request(self, method, endpoint, **kwargs):
        self.requests.append((method, endpoint))
        raise _Sent()


def _req(op, path):
    c = _Conn()
    with pytest.raises(_Sent):
        op(Filesystem(c, None, 'test'), path)
    assert len(c.requests) == 1
    return c.requests[0]


def test_s3_triple_dot_name_after_double_slash():
    stat = lambda fs, p: fs.stat(p)
    delete = lambda fs, p: fs.delete(p, recursive=True)
    assert _req(stat, '//...') == _req(stat, '/...')
    assert _req(stat, '//...') == ('GET', 'v1/files/%2F...?stat=true')
    assert _req(delete, '//...') == _req(delete, '/...')
    assert _req(delete, '//...') == ('DELETE', 'v1/files/%2F...?recursive=true')
