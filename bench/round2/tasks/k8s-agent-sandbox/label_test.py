import io

import pytest

from k8s_agent_sandbox.files.filesystem import Filesystem


class RequestSent(Exception):
    """Raised by the fake connector once a request has been recorded."""


class FakeConnector:
    def __init__(self, sandboxd):
        self._sandboxd = sandboxd
        self.requests = []

    def is_sandboxd(self):
        return self._sandboxd

    def send_request(self, method, endpoint, **kwargs):
        self.requests.append((method, endpoint, kwargs))
        raise RequestSent()


OPS = {
    "delete": lambda fs, p: fs.delete(p, recursive=True),
    "mkdir": lambda fs, p: fs.mkdir(p, parents=True),
    "move": lambda fs, p: fs.move(p, "target"),
    "copy": lambda fs, p: fs.copy(p, "target"),
    "read": lambda fs, p: fs.read(p),
    "read_to": lambda fs, p: fs.read_to(p, io.BytesIO()),
    "write": lambda fs, p: fs.write(p, b"data"),
    "stat": lambda fs, p: fs.stat(p),
    "list": lambda fs, p: fs.list(p),
    "exists": lambda fs, p: fs.exists(p),
    "extract": lambda fs, p: fs.extract(p, b"archive"),
}
UNSAFE_OPS = {
    "read": lambda fs, p: fs.read(p, allow_unsafe_paths=True),
    "read_to": lambda fs, p: fs.read_to(p, io.BytesIO(), allow_unsafe_paths=True),
    "write": lambda fs, p: fs.write(p, b"data", allow_unsafe_paths=True),
}
ROOTS = ("//", "//.", "//./", "///", "////")


def sent(op, path, sandboxd=True):
    """Run op on path and return the single request it sends."""
    connector = FakeConnector(sandboxd)
    with pytest.raises(RequestSent):
        op(Filesystem(connector, None, "test"), path)
    assert len(connector.requests) == 1
    return connector.requests[0]


def target(op, path, sandboxd=True):
    return sent(op, path, sandboxd)[:2]


def assert_refused(op, path, sandboxd=True, error=ValueError):
    connector = FakeConnector(sandboxd)
    with pytest.raises(error):
        op(Filesystem(connector, None, "test"), path)
    assert connector.requests == []


@pytest.mark.parametrize(
    "name", ["delete", "mkdir", "move", "copy", "read", "read_to", "write"]
)
def test_s1_root_is_refused(name):
    for path in ROOTS:
        assert_refused(OPS[name], path)


def test_s1_root_is_refused_for_unsafe_reads():
    for name in ("read", "read_to"):
        for path in ROOTS:
            assert_refused(UNSAFE_OPS[name], path)


@pytest.mark.parametrize("name", ["stat", "list", "exists", "extract"])
def test_s2_root_is_addressed_like_single_slash(name):
    expected = target(OPS[name], "/")
    assert expected[1].split("?")[0] == "v1/files/"
    for path in ROOTS:
        assert target(OPS[name], path) == expected


ABSOLUTE = (
    ("//dir", "/dir"),
    ("//dir/a.txt", "/dir/a.txt"),
    ("//dir//a b.txt", "/dir/a b.txt"),
    ("//./dir/", "/dir"),
    ("///dir/a.txt", "/dir/a.txt"),
    ("////dir/a.txt", "/dir/a.txt"),
)


@pytest.mark.parametrize("name", sorted(OPS))
def test_s3_same_request_as_single_slash(name):
    for path, single in ABSOLUTE:
        assert target(OPS[name], path) == target(OPS[name], single)


@pytest.mark.parametrize("name", sorted(UNSAFE_OPS))
def test_s3_same_request_with_unsafe_paths(name):
    for path, single in ABSOLUTE:
        assert target(UNSAFE_OPS[name], path) == target(UNSAFE_OPS[name], single)


def test_s3_path_stays_absolute():
    assert target(OPS["stat"], "//workspace/a.txt") == (
        "GET", "v1/files/%2Fworkspace/a.txt?stat=true")
    assert target(OPS["write"], "//workspace/a.txt") == (
        "PUT", "v1/files/%2Fworkspace/a.txt")


@pytest.mark.parametrize(
    "path, encoded",
    [
        ("dir/a.txt", "dir/a.txt"),
        ("/dir/a.txt", "%2Fdir/a.txt"),
        ("dir//a.txt", "dir/a.txt"),
        (".//dir/./a.txt", "dir/a.txt"),
        ("/dir//a b.txt", "%2Fdir/a%20b.txt"),
        ("%2F%2Fdir", "%252F%252Fdir"),
    ],
)
def test_s4_other_paths_unchanged(path, encoded):
    assert target(OPS["stat"], path) == ("GET", f"v1/files/{encoded}?stat=true")
    assert target(OPS["write"], path) == ("PUT", f"v1/files/{encoded}")


def test_s4_parent_segments_still_refused():
    for name in ("stat", "delete", "write", "read"):
        for path in ("../a", "dir/../a", "/dir/../a", "//../a", "//dir/../a", "//dir/.."):
            assert_refused(OPS[name], path)


def test_s5_legacy_default_strips_leading_slashes():
    for path in ("dir/a.txt", "/dir/a.txt", "//dir/a.txt", "///dir/a.txt"):
        method, endpoint, kwargs = sent(OPS["write"], path, sandboxd=False)
        assert (method, endpoint) == ("POST", "upload")
        assert kwargs["files"]["file"][0] == "dir/a.txt"
        for name in ("read", "read_to"):
            assert target(OPS[name], path, sandboxd=False) == (
                "GET", "download/dir%2Fa.txt")
    for name in ("write", "read", "read_to"):
        for path in ("/", "//", "///"):
            assert_refused(OPS[name], path, sandboxd=False)


def test_s5_legacy_unsafe_paths_are_verbatim():
    path = "//dir/a.txt"
    _, endpoint, kwargs = sent(UNSAFE_OPS["write"], path, sandboxd=False)
    assert endpoint == "upload"
    assert kwargs["files"]["file"][0] == path
    for name in ("read", "read_to"):
        assert target(UNSAFE_OPS[name], path, sandboxd=False) == (
            "GET", "download/%2F%2Fdir%2Fa.txt")


def test_s5_legacy_list_and_exists_are_verbatim():
    for name in ("list", "exists"):
        assert target(OPS[name], "//dir", sandboxd=False) == ("GET", f"{name}/%2F%2Fdir")
        assert target(OPS[name], "//", sandboxd=False) == ("GET", f"{name}/%2F%2F")


def test_s5_legacy_unsupported_operations():
    for name in ("delete", "mkdir", "move", "copy", "stat", "extract"):
        for path in ("//", "//dir"):
            assert_refused(OPS[name], path, sandboxd=False, error=NotImplementedError)
