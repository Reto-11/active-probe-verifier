import gzip
import io
import sys

import pytest

from srsly._json_api import read_gzip_jsonl, read_jsonl, write_gzip_jsonl

KINDS = ["plain", "stdin", "gzip"]


@pytest.fixture
def read(tmp_path, monkeypatch):
    def _read(kind, text, skip=False):
        if kind == "stdin":
            monkeypatch.setattr(sys, "stdin", io.StringIO(text))
            return read_jsonl("-", skip=skip)
        raw = text.encode("utf8")
        if kind == "plain":
            path = tmp_path / "data.jsonl"
            path.write_bytes(raw)
            return read_jsonl(path, skip=skip)
        path = tmp_path / "data.jsonl.gz"
        with gzip.open(path, "wb") as f:
            f.write(raw)
        return read_gzip_jsonl(path, skip=skip)

    return _read


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize(
    "text, line_no",
    [
        ('bad\n{"id":1}\n', 1),
        ("\nbad\n", 2),
        ('{"id":1}\n\n{"id":2}\nbad\n', 4),
        ('{"id":1}\r\n \t\r\n\r\nbad', 4),
        ("\n" * 500 + '{"id":1}\n' + "\n" * 500 + 'bad\n{"id":2}\n', 1002),
    ],
    ids=["first", "leading_blank", "middle_blank", "crlf_whitespace", "many_blank"],
)
def test_s1_line_number(read, kind, text, line_no):
    with pytest.raises(ValueError) as excinfo:
        list(read(kind, text))
    assert str(excinfo.value) == f"Invalid JSON on line {line_no}: bad"


@pytest.mark.parametrize(
    "line",
    [
        "invalid caf\u00e9",
        "\u65e5\u672c\u8a9e \U0001f600",
        '{"path": "C:\\dir',
        "b'abc'",
        "  \t{'a': 1} \t\r",
    ],
    ids=["accent", "cjk_emoji", "backslash", "bytes_lookalike", "padded"],
)
def test_s2_gzip_message_shows_text(read, line):
    with pytest.raises(ValueError) as excinfo:
        list(read("gzip", '{"id":1}\n' + line + "\n"))
    assert str(excinfo.value) == "Invalid JSON on line 2: " + line.strip()


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("skip", [False, True])
def test_s3_blank_lines_skipped(read, kind, skip):
    text = '\n{"text":"caf\u00e9"}\n  \n\t\n{"id":2}\r\n\r\n \t\r\n{"id":3}\n\n  '
    expected = [{"text": "caf\u00e9"}, {"id": 2}, {"id": 3}]
    assert list(read(kind, text, skip=skip)) == expected


@pytest.mark.parametrize("kind", KINDS)
def test_s3_only_blank_lines(read, kind):
    assert list(read(kind, "\n \t\n\r\n  ")) == []


def test_s3_gzip_append_round_trip(tmp_path):
    path = tmp_path / "data.jsonl.gz"
    data = [{"id": 1}, {"id": 2}]
    write_gzip_jsonl(path, data)
    write_gzip_jsonl(path, data, append=True)
    assert list(read_gzip_jsonl(path)) == data + data


@pytest.mark.parametrize("kind", KINDS)
def test_s4_skip_leaves_out_broken_lines(read, kind):
    text = 'bad\n{"id":1}\n\ninvalid caf\u00e9\n{"id":\n{"id":2}\n0\nbad'
    assert list(read(kind, text, skip=True)) == [{"id": 1}, {"id": 2}, 0]


@pytest.mark.parametrize("kind", KINDS)
def test_s5_records_before_error_are_yielded(read, kind):
    records = iter(read(kind, '{"id":1}\n{"id":2}\nbad\n{"id":3}\n'))
    assert next(records) == {"id": 1}
    assert next(records) == {"id": 2}
    with pytest.raises(ValueError):
        next(records)


@pytest.mark.parametrize("kind", KINDS)
def test_s5_falsy_values_are_records(read, kind):
    result = list(read(kind, '0\nfalse\nnull\n""\n{}\n[]\n'))
    assert result == [0, False, None, "", {}, []]
    assert result[1] is False
