import io
import json

import pytest

import harfile

TARGETS = ["stream", "str", "pathlike"]


class Output:
    """A place to write a HAR file to, and a way to read it back."""

    def __init__(self, kind, tmp_path):
        self._path = tmp_path / "out.har"
        if kind == "stream":
            self.target = io.StringIO()
        elif kind == "str":
            self.target = str(self._path)
        else:
            self.target = self._path

    def read(self):
        if isinstance(self.target, io.StringIO):
            return self.target.getvalue()
        return self._path.read_text()


def url(number):
    return f"http://127.0.0.1/{number}"


def make_entry(number, **overrides):
    entry = {
        "startedDateTime": "2024-01-01T00:00:00+00:00",
        "time": 1,
        "request": harfile.Request(method="GET", url=url(number), httpVersion="HTTP/1.1"),
        "response": harfile.Response(status=200, statusText="OK", httpVersion="HTTP/1.1"),
        "timings": harfile.Timings(send=0, wait=0, receive=0),
    }
    entry.update(overrides)
    return entry


BAD_OVERRIDES = {
    "started": lambda: {"startedDateTime": b"2024"},
    "request": lambda: {"request": harfile.Request(method=b"GET", url=url(99), httpVersion="HTTP/1.1")},
    "response": lambda: {"response": harfile.Response(status=200, statusText=b"OK", httpVersion="HTTP/1.1")},
    "timings": lambda: {"timings": harfile.Timings(send=b"0", wait=0, receive=0)},
    "comment": lambda: {"comment": b"note"},
}


def add_bad(har, kind="comment"):
    har.add_entry(**make_entry(99, **BAD_OVERRIDES[kind]()))


def normal_output(numbers):
    buffer = io.StringIO()
    with harfile.open(buffer) as har:
        for number in numbers:
            har.add_entry(**make_entry(number))
    return buffer.getvalue()


def check_document(text, numbers):
    numbers = list(numbers)
    log = json.loads(text)["log"]
    assert log["version"] == "1.2"
    assert [entry["request"]["url"] for entry in log["entries"]] == [url(n) for n in numbers]
    assert text == normal_output(numbers)


@pytest.mark.parametrize("exc_type", [RuntimeError, KeyboardInterrupt, SystemExit, GeneratorExit])
def test_s1_any_exception_kind(exc_type):
    buffer = io.StringIO()
    error = exc_type("boom")
    with pytest.raises(exc_type) as caught:
        with harfile.open(buffer) as har:
            har.add_entry(**make_entry(0))
            raise error
    assert caught.value is error
    assert har.closed
    check_document(buffer.getvalue(), [0])


@pytest.mark.parametrize("count", [1, 5])
@pytest.mark.parametrize("kind", TARGETS)
def test_s1_targets_and_sizes(kind, count, tmp_path):
    output = Output(kind, tmp_path)
    with pytest.raises(ZeroDivisionError):
        with harfile.open(output.target) as har:
            for number in range(count):
                har.add_entry(**make_entry(number))
            raise ZeroDivisionError
    assert har.closed
    check_document(output.read(), range(count))


def test_s1_passed_in_stream_stays_open():
    buffer = io.StringIO()
    with pytest.raises(ZeroDivisionError):
        with harfile.open(buffer) as har:
            har.add_entry(**make_entry(0))
            raise ZeroDivisionError
    assert not buffer.closed
    check_document(buffer.getvalue(), [0])


@pytest.mark.parametrize("kind", TARGETS)
def test_s2_exception_without_entries_leaves_output_empty(kind, tmp_path):
    output = Output(kind, tmp_path)
    error = ZeroDivisionError()
    with pytest.raises(ZeroDivisionError) as caught:
        with harfile.open(output.target) as har:
            raise error
    assert caught.value is error
    assert har.closed
    assert output.read() == ""


def test_s2_keyboard_interrupt_without_entries():
    buffer = io.StringIO()
    with pytest.raises(KeyboardInterrupt):
        with harfile.open(buffer) as har:
            raise KeyboardInterrupt
    assert har.closed
    assert not buffer.closed
    assert buffer.getvalue() == ""


@pytest.mark.parametrize("bad", sorted(BAD_OVERRIDES))
def test_s3_caught_failure_before_first_entry(bad):
    buffer = io.StringIO()
    with harfile.open(buffer) as har:
        with pytest.raises(Exception):
            add_bad(har, bad)
        har.add_entry(**make_entry(0))
        har.add_entry(**make_entry(1))
    check_document(buffer.getvalue(), [0, 1])


def test_s3_caught_failure_between_entries():
    buffer = io.StringIO()
    with harfile.open(buffer) as har:
        har.add_entry(**make_entry(0))
        with pytest.raises(Exception):
            add_bad(har)
        har.add_entry(**make_entry(1))
    check_document(buffer.getvalue(), [0, 1])


def test_s3_caught_failure_only_then_normal_exit():
    buffer = io.StringIO()
    with harfile.open(buffer) as har:
        with pytest.raises(Exception):
            add_bad(har)
    check_document(buffer.getvalue(), [])


@pytest.mark.parametrize("kind", ["stream", "pathlike"])
def test_s3_first_entry_failure_ends_block(kind, tmp_path):
    output = Output(kind, tmp_path)
    with pytest.raises(Exception):
        with harfile.open(output.target) as har:
            add_bad(har)
    assert har.closed
    assert output.read() == ""


@pytest.mark.parametrize("kind", ["stream", "pathlike"])
def test_s3_later_entry_failure_ends_block(kind, tmp_path):
    output = Output(kind, tmp_path)
    with pytest.raises(Exception):
        with harfile.open(output.target) as har:
            har.add_entry(**make_entry(0))
            add_bad(har)
    assert har.closed
    check_document(output.read(), [0])


def close_explicitly(target):
    har = harfile.open(target)
    har.add_entry(**make_entry(0))
    har.close()
    return har


def close_by_normal_exit(target):
    with harfile.open(target) as har:
        har.add_entry(**make_entry(0))
    return har


def close_by_exception_with_entry(target):
    with pytest.raises(ZeroDivisionError):
        with harfile.open(target) as har:
            har.add_entry(**make_entry(0))
            raise ZeroDivisionError
    return har


def close_by_exception_without_entry(target):
    with pytest.raises(ZeroDivisionError):
        with harfile.open(target) as har:
            raise ZeroDivisionError
    return har


@pytest.mark.parametrize("kind", ["stream", "pathlike"])
@pytest.mark.parametrize(
    "closer, numbers",
    [
        (close_explicitly, [0]),
        (close_by_normal_exit, [0]),
        (close_by_exception_with_entry, [0]),
        (close_by_exception_without_entry, None),
    ],
    ids=["close", "normal-exit", "exception-with-entry", "exception-without-entry"],
)
def test_s4_add_entry_after_close(closer, numbers, kind, tmp_path):
    output = Output(kind, tmp_path)
    har = closer(output.target)
    with pytest.raises(ValueError):
        har.add_entry(**make_entry(1))
    har.close()
    if numbers is None:
        assert output.read() == ""
    else:
        check_document(output.read(), numbers)


def test_s4_add_entry_after_close_inside_block():
    buffer = io.StringIO()
    with pytest.raises(ValueError):
        with harfile.open(buffer) as har:
            har.close()
            har.add_entry(**make_entry(0))
    check_document(buffer.getvalue(), [])


@pytest.mark.parametrize("count", [0, 2])
def test_s5_normal_exit_and_explicit_close(count, tmp_path):
    path = tmp_path / "normal.har"
    with harfile.open(path) as har:
        for number in range(count):
            har.add_entry(**make_entry(number))
    assert har.closed
    check_document(path.read_text(), range(count))

    buffer = io.StringIO()
    har = harfile.open(buffer)
    for number in range(count):
        har.add_entry(**make_entry(number))
    har.close()
    har.close()
    assert har.closed
    assert not buffer.closed
    check_document(buffer.getvalue(), range(count))


@pytest.mark.parametrize("count", [0, 2])
@pytest.mark.parametrize("kind", ["stream", "pathlike"])
def test_s5_exception_after_explicit_close(kind, count, tmp_path):
    output = Output(kind, tmp_path)
    with pytest.raises(ZeroDivisionError):
        with harfile.open(output.target) as har:
            for number in range(count):
                har.add_entry(**make_entry(number))
            har.close()
            raise ZeroDivisionError
    assert har.closed
    check_document(output.read(), range(count))
