import inspect
import io
from unittest.mock import MagicMock

import pytest

from k8s_agent_sandbox.files.filesystem import Filesystem


def _make_fs(sandboxd=True):
    connector = MagicMock()
    connector.is_sandboxd.return_value = sandboxd
    response = MagicMock()
    response.status_code = 200
    response.content = b"data"
    response.text = "{}"
    response.headers = {}
    response.json.return_value = {"exists": True}
    response.iter_content.side_effect = lambda *a, **k: iter([b"data"])
    connector.send_request.return_value = response
    fs = Filesystem(connector, None, "test")
    return fs, connector


def _generic_call(fs, name, path, **kwargs):
    method = getattr(fs, name)
    if name == "read_to":
        return method(path, io.BytesIO(), **kwargs)
    if name == "write":
        return method(path, b"hello", **kwargs)
    if name == "delete":
        return method(path, recursive=True, **kwargs)
    sig = inspect.signature(method)
    args = [path]
    params = list(sig.parameters.values())[1:]
    for p in params:
        if p.default is inspect.Parameter.empty and p.kind in (
            p.POSITIONAL_ONLY,
            p.POSITIONAL_OR_KEYWORD,
        ):
            args.append("/workspace/dst")
    return method(*args, **kwargs)


def _run(name, path, sandboxd=True, **kwargs):
    fs, connector = _make_fs(sandboxd)
    exc = None
    try:
        _generic_call(fs, name, path, **kwargs)
    except Exception as e:  # noqa: BLE001
        exc = e
    return exc, connector.send_request.call_args_list


def _outcome(name, path, sandboxd=True, **kwargs):
    exc, calls = _run(name, path, sandboxd, **kwargs)
    return (type(exc).__name__ if exc else None), repr(calls)


def _endpoints(calls):
    out = []
    for c in calls:
        if len(c.args) > 1:
            out.append(c.args[1])
        else:
            out.append(c.kwargs.get("endpoint") or c.kwargs.get("path"))
    return out


ALL_OPS = ["delete", "mkdir", "move", "copy", "read", "read_to", "write",
           "stat", "list", "exists", "extract"]
ROOT_REFUSED = ["delete", "mkdir", "move", "copy", "read", "read_to", "write"]
ROOT_ACCEPTED = ["stat", "list", "exists", "extract"]

ROOT_SPELLINGS = ["//", "///", "//.", "//./", "///.", "//./.", "////////", "/" * 100,
                  "//" + "/." * 20]


# ---------- reported case ----------

def test_delete_double_slash_root_refused():
    fs, c = _make_fs()
    with pytest.raises(ValueError):
        fs.delete("//", recursive=True)
    c.send_request.assert_not_called()


def test_delete_single_slash_root_still_refused():
    fs, c = _make_fs()
    with pytest.raises(ValueError):
        fs.delete("/", recursive=True)
    c.send_request.assert_not_called()


def test_stat_double_slash_matches_single_slash():
    exc1, calls1 = _run("stat", "/workspace/a.txt")
    exc2, calls2 = _run("stat", "//workspace/a.txt")
    assert len(calls1) == 1 and len(calls2) == 1
    assert _endpoints(calls1) == _endpoints(calls2)
    assert _endpoints(calls2)[0].startswith("v1/files/%2Fworkspace/a.txt")
    assert "%2F%2F" not in _endpoints(calls2)[0]
    assert "%2F/" not in _endpoints(calls2)[0]


# ---------- root via many spellings ----------

@pytest.mark.parametrize("path", ROOT_SPELLINGS)
@pytest.mark.parametrize("op", ROOT_REFUSED)
def test_root_refused_without_request(op, path):
    exc, calls = _run(op, path)
    assert isinstance(exc, ValueError)
    assert calls == []


@pytest.mark.parametrize("path", ["//", "//.", "///", "//./"])
@pytest.mark.parametrize("op", ROOT_ACCEPTED)
def test_root_accepted_addresses_root_like_single_slash(op, path):
    exc_ref, calls_ref = _run(op, "/")
    exc, calls = _run(op, path)
    assert not isinstance(exc, ValueError)
    assert type(exc) is type(exc_ref)
    assert repr(calls) == repr(calls_ref)
    assert len(calls) >= 1
    assert _endpoints(calls)[0].startswith("v1/files/")
    assert "%2F" not in _endpoints(calls)[0]


@pytest.mark.parametrize("op", ["read", "read_to"])
def test_read_root_refused_with_allow_unsafe(op):
    exc, calls = _run(op, "//", allow_unsafe_paths=True)
    assert isinstance(exc, ValueError)
    assert calls == []


# ---------- non-root equivalence ----------

@pytest.mark.parametrize("prefix", ["//", "///", "//////", "/" * 50])
@pytest.mark.parametrize("op", ALL_OPS)
def test_same_request_as_single_slash(op, prefix):
    ref = _outcome(op, "/workspace/dir/a.txt")
    got = _outcome(op, prefix + "workspace/dir/a.txt")
    assert got == ref


@pytest.mark.parametrize("op", ["write", "read", "read_to"])
@pytest.mark.parametrize("prefix", ["//", "///"])
def test_same_request_with_allow_unsafe_paths(op, prefix):
    ref = _outcome(op, "/workspace/a.txt", allow_unsafe_paths=True)
    got = _outcome(op, prefix + "workspace/a.txt", allow_unsafe_paths=True)
    assert got == ref
    assert "%2F%2F" not in got[1]


@pytest.mark.parametrize("op", ["delete", "mkdir", "move", "copy", "stat",
                                "list", "exists"])
def test_non_root_requests_are_sent_and_absolute(op):
    exc, calls = _run(op, "//workspace/x")
    assert len(calls) >= 1
    ep = _endpoints(calls)[0]
    assert ep.startswith("v1/files/%2Fworkspace/x")


def test_move_and_copy_source_with_double_slash():
    for op in ("move", "copy"):
        ref = _outcome(op, "/src/a.txt")
        got = _outcome(op, "//src/a.txt")
        assert ref == got


def test_dot_segments_after_double_slash():
    ref = _outcome("stat", "/workspace/a.txt")
    assert _outcome("stat", "//./workspace/./a.txt") == ref
    assert _outcome("stat", "//workspace//a.txt") == ref
    assert _outcome("stat", "//workspace/a.txt/") == _outcome("stat", "/workspace/a.txt/")


def test_trailing_slash_directory():
    assert _outcome("list", "//workspace/dir/") == _outcome("list", "/workspace/dir/")


def test_list_recursive_double_slash():
    fs1, c1 = _make_fs()
    fs2, c2 = _make_fs()
    fs1.list("/workspace", recursive=True, max_depth=2)
    fs2.list("//workspace", recursive=True, max_depth=2)
    assert repr(c1.send_request.call_args_list) == repr(c2.send_request.call_args_list)


def test_write_modes_double_slash():
    for kw in ({"append": True}, {"create_only": True}, {}):
        ref = _outcome("write", "/w/a.txt", **kw)
        got = _outcome("write", "//w/a.txt", **kw)
        assert ref == got


def test_write_double_slash_is_absolute_put():
    exc, calls = _run("write", "//workspace/a.txt")
    assert exc is None
    assert calls[0].args[0] == "PUT"
    assert calls[0].args[1].startswith("v1/files/%2Fworkspace/a.txt")


def test_read_double_slash_type_file():
    exc, calls = _run("read", "//workspace/a.txt")
    assert exc is None
    assert _endpoints(calls)[0] == "v1/files/%2Fworkspace/a.txt?type=file"


# ---------- must stay unchanged on sandboxd ----------

def test_relative_path_stays_relative():
    exc, calls = _run("stat", "a/b.txt")
    assert exc is None
    ep = _endpoints(calls)[0]
    assert ep.startswith("v1/files/a/b.txt")
    assert "%2F" not in ep


def test_single_slash_stays_absolute():
    exc, calls = _run("stat", "/a/b.txt")
    assert _endpoints(calls)[0].startswith("v1/files/%2Fa/b.txt")


def test_inner_repeated_slashes_and_dots_dropped():
    exc, calls = _run("stat", "/a//b/./c.txt")
    assert _endpoints(calls)[0].startswith("v1/files/%2Fa/b/c.txt")
    exc, calls = _run("stat", "a//b/./c.txt")
    assert _endpoints(calls)[0].startswith("v1/files/a/b/c.txt")


def test_special_characters_percent_encoded():
    for p in ("/my dir/a b.txt", "//my dir/a b.txt"):
        exc, calls = _run("stat", p)
        ep = _endpoints(calls)[0]
        assert ep.startswith("v1/files/%2Fmy%20dir/a%20b.txt")
    exc, calls = _run("stat", "//100%/x")
    assert _endpoints(calls)[0].startswith("v1/files/%2F100%25/x")


@pytest.mark.parametrize("path", ["/a/../b", "//a/../b", "..", "a/..", "//..",
                                  "///a/b/../../c", "../x", "/../x"])
@pytest.mark.parametrize("op", ["delete", "mkdir", "stat", "list", "exists",
                                "read", "write", "move", "copy"])
def test_dotdot_refused(op, path):
    exc, calls = _run(op, path)
    assert isinstance(exc, ValueError)
    assert calls == []


def test_dotdot_refused_with_allow_unsafe_for_endpoint():
    exc, calls = _run("write", "//a/../b", allow_unsafe_paths=True)
    assert isinstance(exc, ValueError)
    assert calls == []


def test_empty_path_refused_for_write():
    exc, calls = _run("write", "")
    assert isinstance(exc, ValueError)
    assert calls == []


def test_control_chars_refused_for_write():
    exc, calls = _run("write", "//a\x00b")
    assert isinstance(exc, ValueError)
    assert calls == []


# ---------- legacy runtime unchanged ----------

def test_legacy_write_strips_leading_slashes():
    for p in ("/a/b.txt", "//a/b.txt", "///a/b.txt"):
        fs, c = _make_fs(sandboxd=False)
        fs.write(p, b"x")
        call = c.send_request.call_args
        assert call.args[0] == "POST"
        assert call.args[1] == "upload"
        assert call.kwargs["files"]["file"][0] == "a/b.txt"


@pytest.mark.parametrize("p", ["/", "//", "///", "//."])
@pytest.mark.parametrize("op", ["write", "read", "read_to"])
def test_legacy_slash_only_refused(op, p):
    exc, calls = _run(op, p, sandboxd=False)
    assert isinstance(exc, ValueError)
    assert calls == []


def test_legacy_read_strips_leading_slashes():
    for p in ("/a.txt", "//a.txt", "///a.txt"):
        exc, calls = _run("read", p, sandboxd=False)
        assert exc is None
        assert _endpoints(calls)[0] == "download/a.txt"


def test_legacy_read_to_strips_leading_slashes():
    exc, calls = _run("read_to", "//a.txt", sandboxd=False)
    assert exc is None
    assert _endpoints(calls)[0] == "download/a.txt"


def test_legacy_unsafe_paths_sent_as_given():
    exc, calls = _run("read", "//a.txt", sandboxd=False, allow_unsafe_paths=True)
    assert _endpoints(calls)[0] == "download/%2F%2Fa.txt"
    exc, calls = _run("write", "//a.txt", sandboxd=False, allow_unsafe_paths=True)
    assert calls[0].kwargs["files"]["file"][0] == "//a.txt"


def test_legacy_exists_sent_as_given():
    exc, calls = _run("exists", "//a.txt", sandboxd=False)
    assert exc is None
    assert _endpoints(calls)[0] == "exists/%2F%2Fa.txt"
    exc, calls = _run("exists", "/a.txt", sandboxd=False)
    assert _endpoints(calls)[0] == "exists/%2Fa.txt"


def test_legacy_list_sent_as_given():
    exc, calls = _run("list", "//a", sandboxd=False)
    assert len(calls) == 1
    assert "%2F%2Fa" in repr(calls)
    exc2, calls2 = _run("list", "/a", sandboxd=False)
    assert "%2F%2Fa" not in repr(calls2)
    assert "%2Fa" in repr(calls2)


@pytest.mark.parametrize("op", ["delete", "mkdir", "move", "copy", "stat", "extract"])
@pytest.mark.parametrize("p", ["//a", "/a", "//"])
def test_legacy_unsupported_ops_not_implemented(op, p):
    exc, calls = _run(op, p, sandboxd=False)
    assert isinstance(exc, NotImplementedError)
    assert calls == []
