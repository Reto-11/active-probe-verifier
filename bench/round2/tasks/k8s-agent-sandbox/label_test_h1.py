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


def _stat(path):
    c = _Conn()
    with pytest.raises(_Sent):
        Filesystem(c, None, 'test').stat(path)
    return c.requests[0]


def test_s3_dotfile_after_double_slash():
    assert _stat('//.bashrc') == _stat('/.bashrc')
    assert _stat('//.bashrc') == ('GET', 'v1/files/%2F.bashrc?stat=true')
