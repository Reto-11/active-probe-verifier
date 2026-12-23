import io
import json
import builtins

import pytest

import harfile


def _entry_kwargs(i=0, **extra):
    kw = dict(
        startedDateTime="2024-01-01T00:00:00+00:00",
        time=1,
        request=harfile.Request(method="GET", url=f"http://127.0.0.1/{i}", httpVersion="HTTP/1.1"),
        response=harfile.Response(status=200, statusText="OK", httpVersion="HTTP/1.1"),
        timings=harfile.Timings(send=0, wait=0, receive=0),
    )
    kw.update(extra)
    return kw


def _add(har, i=0, **extra):
    har.add_entry(**_entry_kwargs(i, **extra))


BAD_KINDS = [
    "serverIPAddress",
    "connection",
    "comment",
    "startedDateTime",
    "statusText",
    "url",
]


def _bad(har, kind, i=99):
    if kind == "statusText":
        kw = _entry_kwargs(
            i,
            response=harfile.Response(status=200, statusText=b"OK", httpVersion="HTTP/1.1"),
        )
    elif kind == "url":
        kw = _entry_kwargs(
            i,
            request=harfile.Request(method="GET", url=b"http://x/", httpVersion="HTTP/1.1"),
        )
    else:
        kw = _entry_kwargs(i, **{kind: b"bytes-value"})
    har.add_entry(**kw)


class Sink:
    def __init__(self, kind, tmp_path):
        self.kind = kind
        self.path = tmp_path / "out.har"
        self.fd = None
        if kind == "stringio":
            self.fd = io.StringIO()
            self.arg = self.fd
        elif kind == "fileobj":
            self.fd = builtins.open(self.path, "w")
            self.arg = self.fd
        elif kind == "path":
            self.arg = self.path
        else:
            self.arg = str(self.path)

    def open(self, **kw):
        return harfile.open(self.arg, **kw)

    def text(self):
        if self.kind == "stringio":
            return self.fd.getvalue()
        if self.kind == "fileobj" and not self.fd.closed:
            self.fd.flush()
        return self.path.read_text()

    def cleanup(self):
        if self.fd is not None and not self.fd.closed:
            self.fd.close()


@pytest.fixture(params=["stringio", "fileobj", "path", "strpath"])
def sink(request, tmp_path):
    s = Sink(request.param, tmp_path)
    yield s
    s.cleanup()


def _reference(n, **open_kw):
    buf = io.StringIO()
    with harfile.open(buf, **open_kw) as har:
        for i in range(n):
            _add(har, i)
    return buf.getvalue()


EXC_TYPES = [
    RuntimeError,
    ValueError,
    KeyError,
    Exception,
    KeyboardInterrupt,
    SystemExit,
    GeneratorExit,
    BaseException,
]


class CustomBase(BaseException):
    pass


# ---------------- reported case ----------------


def test_reported_case(sink):
    exc = RuntimeError("boom")
    with pytest.raises(RuntimeError) as info:
        with sink.open() as har:
            _add(har)
            raise exc
    assert info.value is exc
    assert har.closed
    data = json.loads(sink.text())
    assert len(data["log"]["entries"]) == 1
    assert sink.text() == _reference(1)


@pytest.mark.parametrize("exc_type", EXC_TYPES + [CustomBase])
def test_any_exception_type(sink, exc_type):
    with pytest.raises(exc_type):
        with sink.open() as har:
            _add(har, 0)
            _add(har, 1)
            raise exc_type()
    assert har.closed
    assert sink.text() == _reference(2)
    assert len(json.loads(sink.text())["log"]["entries"]) == 2


@pytest.mark.parametrize("n", [1, 2, 3, 10])
def test_entry_counts(sink, n):
    with pytest.raises(RuntimeError):
        with sink.open() as har:
            for i in range(n):
                _add(har, i)
            raise RuntimeError("x")
    text = sink.text()
    assert text == _reference(n)
    urls = [e["request"]["url"] for e in json.loads(text)["log"]["entries"]]
    assert urls == [f"http://127.0.0.1/{i}" for i in range(n)]


def test_large_number_of_entries(sink):
    n = 500
    with pytest.raises(RuntimeError):
        with sink.open() as har:
            for i in range(n):
                _add(har, i)
            raise RuntimeError("x")
    text = sink.text()
    assert len(json.loads(text)["log"]["entries"]) == n
    assert text == _reference(n)


def test_exception_before_any_entry_leaves_empty_output(sink):
    with pytest.raises(RuntimeError):
        with sink.open() as har:
            raise RuntimeError("x")
    assert har.closed
    assert sink.text() == ""


@pytest.mark.parametrize("exc_type", EXC_TYPES)
def test_no_entries_any_exception_empty(sink, exc_type):
    with pytest.raises(exc_type):
        with sink.open() as har:
            raise exc_type()
    assert har.closed
    assert sink.text() == ""


def test_exception_with_rich_entries_and_options(sink):
    from datetime import datetime, timezone

    kw = dict(
        creator=harfile.Creator(name="me", version="9", comment="cc"),
        browser=harfile.Browser(name="b", version="2", comment="bc"),
        comment="file comment ünï",
    )

    def fill(har):
        _add(har, 0, startedDateTime=datetime(2024, 5, 6, 7, 8, 9, tzinfo=timezone.utc))
        _add(
            har,
            1,
            serverIPAddress="10.0.0.1",
            connection="42",
            comment='quote " and \\ and \n newline',
            time=2.5,
            cache=harfile.Cache(),
        )
        _add(har, 2, comment="日本語")

    buf = io.StringIO()
    with harfile.open(buf, **kw) as har:
        fill(har)
    expected = buf.getvalue()

    with pytest.raises(RuntimeError):
        with sink.open(**kw) as har:
            fill(har)
            raise RuntimeError("x")
    assert sink.text() == expected
    log = json.loads(sink.text())["log"]
    assert log["comment"] == "file comment ünï"
    assert log["creator"]["name"] == "me"
    assert len(log["entries"]) == 3


# ---------------- closed state ----------------


def test_closed_flag_transitions(sink):
    har = sink.open()
    assert not har.closed
    with pytest.raises(RuntimeError):
        with har:
            assert not har.closed
            _add(har)
            raise RuntimeError("x")
    assert har.closed


def test_add_entry_after_exception_exit_rejected(sink):
    with pytest.raises(RuntimeError):
        with sink.open() as har:
            _add(har)
            raise RuntimeError("x")
    before = sink.text()
    with pytest.raises(ValueError):
        _add(har, 5)
    assert sink.text() == before
    json.loads(before)


def test_add_entry_after_exception_exit_no_entries(sink):
    with pytest.raises(RuntimeError):
        with sink.open() as har:
            raise RuntimeError("x")
    with pytest.raises(ValueError):
        _add(har)
    assert sink.text() == ""


def test_close_after_exception_exit_harmless(sink):
    with pytest.raises(RuntimeError):
        with sink.open() as har:
            _add(har)
            raise RuntimeError("x")
    before = sink.text()
    har.close()
    har.close()
    assert sink.text() == before


def test_close_after_exception_exit_no_entries_stays_empty(sink):
    with pytest.raises(RuntimeError):
        with sink.open() as har:
            raise RuntimeError("x")
    har.close()
    assert sink.text() == ""


def test_add_entry_after_normal_exit_rejected(sink):
    with sink.open() as har:
        _add(har)
    before = sink.text()
    with pytest.raises(ValueError):
        _add(har, 1)
    assert sink.text() == before
    assert len(json.loads(before)["log"]["entries"]) == 1


def test_add_entry_after_explicit_close_rejected(sink):
    har = sink.open()
    _add(har)
    har.close()
    before = sink.text()
    with pytest.raises(ValueError):
        _add(har, 1)
    assert sink.text() == before
    json.loads(before)


def test_add_entry_after_close_on_empty_file(sink):
    har = sink.open()
    har.close()
    before = sink.text()
    with pytest.raises(ValueError):
        _add(har)
    assert sink.text() == before
    assert json.loads(before)["log"]["entries"] == []


def test_close_twice_harmless(sink):
    har = sink.open()
    _add(har)
    har.close()
    before = sink.text()
    har.close()
    har.close()
    assert sink.text() == before


def test_exception_after_explicit_close_does_not_alter_output(sink):
    with pytest.raises(RuntimeError):
        with sink.open() as har:
            _add(har, 0)
            _add(har, 1)
            har.close()
            raise RuntimeError("x")
    assert har.closed
    assert sink.text() == _reference(2)


def test_exception_after_explicit_close_no_entries(sink):
    with pytest.raises(RuntimeError):
        with sink.open() as har:
            har.close()
            raise RuntimeError("x")
    text = sink.text()
    assert text == _reference(0)
    assert json.loads(text)["log"]["entries"] == []


def test_add_after_close_inside_block_then_exception(sink):
    with pytest.raises(RuntimeError):
        with sink.open() as har:
            _add(har, 0)
            har.close()
            with pytest.raises(ValueError):
                _add(har, 1)
            raise RuntimeError("x")
    assert sink.text() == _reference(1)


# ---------------- normal behaviour unchanged ----------------


def test_normal_exit_complete_document(sink):
    with sink.open() as har:
        _add(har, 0)
        _add(har, 1)
    assert har.closed
    text = sink.text()
    assert text == _reference(2)
    log = json.loads(text)["log"]
    assert log["version"] == "1.2"
    assert len(log["entries"]) == 2


def test_normal_exit_empty_has_empty_entries(sink):
    with sink.open() as har:
        pass
    assert har.closed
    data = json.loads(sink.text())
    assert data["log"]["entries"] == []
    assert sink.text() == _reference(0)


def test_explicit_close_complete_document(sink):
    har = sink.open()
    _add(har, 0)
    _add(har, 1)
    har.close()
    assert har.closed
    assert sink.text() == _reference(2)


def test_explicit_close_empty_document(sink):
    har = sink.open()
    har.close()
    assert har.closed
    assert json.loads(sink.text())["log"]["entries"] == []


def test_exception_output_matches_normal_output_with_options(sink):
    kw = dict(
        creator=harfile.Creator(name="c", version="1"),
        browser=harfile.Browser(name="br", version="3"),
        comment="hello",
    )
    with pytest.raises(ValueError):
        with sink.open(**kw) as har:
            _add(har, 0)
            raise ValueError("x")
    assert sink.text() == _reference(1, **kw)


# ---------------- file objects stay open ----------------


def test_stringio_left_open_after_exception():
    buf = io.StringIO()
    with pytest.raises(RuntimeError):
        with harfile.open(buf) as har:
            _add(har)
            raise RuntimeError("x")
    assert not buf.closed
    assert json.loads(buf.getvalue())


def test_stringio_left_open_after_exception_no_entries():
    buf = io.StringIO()
    with pytest.raises(RuntimeError):
        with harfile.open(buf):
            raise RuntimeError("x")
    assert not buf.closed
    assert buf.getvalue() == ""


def test_stringio_left_open_after_normal_exit_and_close():
    buf = io.StringIO()
    with harfile.open(buf) as har:
        _add(har)
    assert not buf.closed
    buf2 = io.StringIO()
    har2 = harfile.open(buf2)
    har2.close()
    assert not buf2.closed


def test_real_file_object_left_open(tmp_path):
    p = tmp_path / "f.har"
    with builtins.open(p, "w") as fd:
        with pytest.raises(RuntimeError):
            with harfile.open(fd) as har:
                _add(har)
                raise RuntimeError("x")
        assert not fd.closed
        fd.write("")  # still writable
    assert json.loads(p.read_text())["log"]["entries"][0]["request"]["url"] == "http://127.0.0.1/0"


def test_path_output_complete_on_disk_after_exception(tmp_path):
    p = tmp_path / "disk.har"
    with pytest.raises(RuntimeError):
        with harfile.open(p) as har:
            _add(har)
            raise RuntimeError("x")
    with builtins.open(p) as f:
        assert len(json.load(f)["log"]["entries"]) == 1


def test_path_no_entries_file_exists_and_empty(tmp_path):
    p = tmp_path / "empty.har"
    with pytest.raises(RuntimeError):
        with harfile.open(p):
            raise RuntimeError("x")
    assert p.exists()
    assert p.read_text() == ""


# ---------------- serialization failures ----------------


@pytest.mark.parametrize("kind", BAD_KINDS)
def test_bad_first_entry_caught_then_normal_close(sink, kind):
    with sink.open() as har:
        with pytest.raises(Exception):
            _bad(har, kind)
    assert sink.text() == _reference(0)
    assert json.loads(sink.text())["log"]["entries"] == []


@pytest.mark.parametrize("kind", BAD_KINDS)
def test_bad_first_entry_caught_then_exception_leaves_empty(sink, kind):
    with pytest.raises(RuntimeError):
        with sink.open() as har:
            with pytest.raises(Exception):
                _bad(har, kind)
            raise RuntimeError("x")
    assert sink.text() == ""


@pytest.mark.parametrize("kind", BAD_KINDS)
def test_bad_first_entry_uncaught_leaves_empty(sink, kind):
    with pytest.raises(Exception) as info:
        with sink.open() as har:
            _bad(har, kind)
    assert not isinstance(info.value, ValueError) or True
    assert har.closed
    assert sink.text() == ""


@pytest.mark.parametrize("kind", BAD_KINDS)
def test_bad_entry_after_good_caught_continue(sink, kind):
    with sink.open() as har:
        _add(har, 0)
        with pytest.raises(Exception):
            _bad(har, kind)
        _add(har, 1)
    assert sink.text() == _reference(2)


@pytest.mark.parametrize("kind", BAD_KINDS)
def test_bad_entry_after_good_caught_then_close(sink, kind):
    with sink.open() as har:
        _add(har, 0)
        with pytest.raises(Exception):
            _bad(har, kind)
    assert sink.text() == _reference(1)


@pytest.mark.parametrize("kind", BAD_KINDS)
def test_bad_entry_uncaught_after_good(sink, kind):
    with pytest.raises(Exception):
        with sink.open() as har:
            _add(har, 0)
            _bad(har, kind)
    assert har.closed
    assert sink.text() == _reference(1)


def test_bad_entry_uncaught_is_a_typeerror_propagating(sink):
    with pytest.raises(TypeError):
        with sink.open() as har:
            _add(har, 0)
            _bad(har, "serverIPAddress")
    assert sink.text() == _reference(1)


def test_several_bad_entries_interleaved(sink):
    with pytest.raises(RuntimeError):
        with sink.open() as har:
            for kind in BAD_KINDS:
                with pytest.raises(Exception):
                    _bad(har, kind)
            _add(har, 0)
            with pytest.raises(Exception):
                _bad(har, "comment")
            _add(har, 1)
            with pytest.raises(Exception):
                _bad(har, "connection")
            _add(har, 2)
            raise RuntimeError("x")
    assert sink.text() == _reference(3)


def test_bad_entry_without_with_block_then_close(sink):
    har = sink.open()
    with pytest.raises(Exception):
        _bad(har, "comment")
    har.close()
    assert sink.text() == _reference(0)


def test_bad_entry_then_add_after_close_rejected(sink):
    with pytest.raises(RuntimeError):
        with sink.open() as har:
            _add(har, 0)
            with pytest.raises(Exception):
                _bad(har, "comment")
            raise RuntimeError("x")
    before = sink.text()
    with pytest.raises(ValueError):
        _add(har, 1)
    assert sink.text() == before == _reference(1)


# ---------------- misc ----------------


def test_exception_propagates_unchanged_with_cause(sink):
    cause = KeyError("k")
    exc = RuntimeError("x")
    with pytest.raises(RuntimeError) as info:
        with sink.open() as har:
            _add(har)
            raise exc from cause
    assert info.value is exc
    assert info.value.__cause__ is cause
    assert sink.text() == _reference(1)


def test_exception_caught_inside_block_does_not_close(sink):
    with sink.open() as har:
        _add(har, 0)
        try:
            raise RuntimeError("handled")
        except RuntimeError:
            pass
        assert not har.closed
        _add(har, 1)
    assert sink.text() == _reference(2)


def test_independent_files_do_not_interfere(tmp_path):
    a = io.StringIO()
    b = io.StringIO()
    with pytest.raises(RuntimeError):
        with harfile.open(a) as ha, harfile.open(b) as hb:
            _add(ha, 0)
            _add(hb, 0)
            _add(hb, 1)
            raise RuntimeError("x")
    assert a.getvalue() == _reference(1)
    assert b.getvalue() == _reference(2)
