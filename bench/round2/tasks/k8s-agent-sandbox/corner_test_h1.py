import pytest

from k8s_agent_sandbox.files.filesystem import Filesystem


class RequestSent(Exception):
    pass


class FakeConnector:
    def __init__(self):
        self.requests = []

    def is_sandboxd(self):
        return True

    def send_request(self, method, endpoint, **kwargs):
        self.requests.append((method, endpoint))
        raise RequestSent()


def test_s4_dot_only_name_stays_absolute_file_path():
    connector = FakeConnector()
    fs = Filesystem(connector, None, 'test')
    with pytest.raises(RequestSent):
        fs.stat('/...')
    assert connector.requests == [('GET', 'v1/files/%2F...?stat=true')]
