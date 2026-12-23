import gzip
import io
import sys

import pytest

from srsly._json_api import read_gzip_jsonl, read_jsonl


@pytest.fixture(params=["plain", "plain_str_path", "stdin", "gzip"])
def reader(request, tmp_path, monkeypatch):
    """Return a function(data: bytes, skip=False) -> iterator of records."""
    kind = request.param

    def make(data, skip=False):
        if isinstance(data, str):
            data = data.encode("utf8")
        if kind == "plain":
            p = tmp_path / "data.jsonl"
            p.write_bytes(data)
            return read_jsonl(p, skip=skip)
        if kind == "plain_str_path":
            p = tmp_path / "data_s.jsonl"
            p.write_bytes(data)
            return read_jsonl(str(p), skip=skip)
        if kind == "stdin":
            wrapper = io.TextIOWrapper(io.BytesIO(data), encoding="utf8")
            monkeypatch.setattr(sys, "stdin", wrapper)
            return read_jsonl("-", skip=skip)
        p = tmp_path / "data.jsonl.gz"
        with gzip.open(p, "wb") as f:
            f.write(data)
        return read_gzip_jsonl(p, skip=skip)

    return make


def error_of(reader, data, skip=False):
    with pytest.raises(ValueError) as excinfo:
        list(reader(data, skip=skip))
    return str(excinfo.value)


# ---- reported case ----

def test_reported_case(reader):
    content = '{"id":1}\n\n{"id":2}\ninvalid café\n'
    assert error_of(reader, content) == "Invalid JSON on line 4: invalid café"


def test_reported_case_without_blank(reader):
    content = '{"id":1}\n{"id":2}\ninvalid café\n'
    assert error_of(reader, content) == "Invalid JSON on line 3: invalid café"


def test_reported_case_skip(reader):
    content = '{"id":1}\n\n{"id":2}\ninvalid café\n'
    assert list(reader(content, skip=True)) == [{"id": 1}, {"id": 2}]


def test_error_is_valueerror_type(reader):
    with pytest.raises(ValueError):
        list(reader('bad\n'))


# ---- line numbering ----

def test_first_line_broken(reader):
    assert error_of(reader, 'bad\n{"a":1}\n') == "Invalid JSON on line 1: bad"


def test_broken_line_no_trailing_newline(reader):
    assert error_of(reader, '{"a":1}\nbad') == "Invalid JSON on line 2: bad"


def test_leading_blank_lines(reader):
    assert error_of(reader, '\n\n\nbad\n') == "Invalid JSON on line 4: bad"


def test_blank_lines_between(reader):
    content = '{"a":1}\n\n\n\n{"a":2}\n\nbad\n'
    assert error_of(reader, content) == "Invalid JSON on line 7: bad"


def test_whitespace_only_lines_count(reader):
    content = '{"a":1}\n   \n\t\n \t \nbad\n'
    assert error_of(reader, content) == "Invalid JSON on line 5: bad"


def test_whitespace_only_lines_skipped_records(reader):
    content = '{"a":1}\n   \n\t\n \t \n{"a":2}\n'
    assert list(reader(content)) == [{"a": 1}, {"a": 2}]


def test_crlf_line_endings(reader):
    content = '{"a":1}\r\n\r\n{"a":2}\r\nbad café\r\n'
    assert error_of(reader, content) == "Invalid JSON on line 4: bad café"


def test_crlf_records(reader):
    content = '{"a":1}\r\n\r\n   \r\n{"a":2}\r\n'
    assert list(reader(content)) == [{"a": 1}, {"a": 2}]


def test_mixed_line_endings(reader):
    content = '{"a":1}\r\n\n{"a":2}\n\r\nbad\n'
    assert error_of(reader, content) == "Invalid JSON on line 5: bad"


def test_broken_line_after_skipped_broken_line_without_skip_first_raised(reader):
    content = 'bad1\n\nbad2\n'
    assert error_of(reader, content) == "Invalid JSON on line 1: bad1"


def test_unicode_separator_inside_line_is_not_line_break(reader):
    content = '{"a":1}\nbad\u2028x\n'
    assert error_of(reader, content) == "Invalid JSON on line 2: bad\u2028x"


def test_line_numbers_after_several_valid_lines(reader):
    lines = ['{"i":%d}' % i for i in range(10)] + ["oops"]
    content = "\n".join(lines) + "\n"
    assert error_of(reader, content) == "Invalid JSON on line 11: oops"


# ---- error text ----

def test_text_stripped_of_surrounding_whitespace(reader):
    content = '{"a":1}\n  \t bad text \t \n'
    assert error_of(reader, content) == "Invalid JSON on line 2: bad text"


def test_text_is_decoded_not_bytes_repr(reader):
    msg = error_of(reader, 'naïve ünïcode ☃ 日本\n')
    assert msg == "Invalid JSON on line 1: naïve ünïcode ☃ 日本"
    assert "b'" not in msg
    assert "\\x" not in msg


def test_text_ascii(reader):
    assert error_of(reader, '{"a": }\n') == 'Invalid JSON on line 1: {"a": }'


def test_text_has_no_line_ending(reader):
    msg = error_of(reader, 'bad\r\n')
    assert msg == "Invalid JSON on line 1: bad"


def test_truncated_json_line(reader):
    msg = error_of(reader, '{"a":1}\n{"a": [1, 2\n')
    assert msg == 'Invalid JSON on line 2: {"a": [1, 2'


# ---- same result across sources ----

def test_same_error_across_sources(tmp_path, monkeypatch):
    content = '{"id":1}\n\n  \n{"id":2}\r\ninvalid café\n{"id":3}\n'
    data = content.encode("utf8")
    p = tmp_path / "a.jsonl"
    p.write_bytes(data)
    g = tmp_path / "a.jsonl.gz"
    with gzip.open(g, "wb") as f:
        f.write(data)
    monkeypatch.setattr(
        sys, "stdin", io.TextIOWrapper(io.BytesIO(data), encoding="utf8")
    )
    msgs = []
    for it in (read_jsonl(p), read_jsonl("-"), read_gzip_jsonl(g)):
        with pytest.raises(ValueError) as e:
            list(it)
        msgs.append(str(e.value))
    assert msgs[0] == msgs[1] == msgs[2]
    assert msgs[0] == "Invalid JSON on line 5: invalid café"


# ---- records ----

def test_valid_records_all_values(reader):
    content = '0\nfalse\nnull\n""\n{}\n[]\ntrue\n1.5\n"x"\n'
    assert list(reader(content)) == [0, False, None, "", {}, [], True, 1.5, "x"]


def test_falsy_values_with_blanks(reader):
    content = '\n0\n\nfalse\n \nnull\n\t\n""\n{}\n[]\n\n'
    assert list(reader(content)) == [0, False, None, "", {}, []]


def test_falsy_values_then_error_line(reader):
    content = '0\n\nnull\n[]\nbad\n'
    assert error_of(reader, content) == "Invalid JSON on line 5: bad"


def test_empty_input(reader):
    assert list(reader("")) == []


def test_only_blank_lines(reader):
    assert list(reader("\n\n  \n\t\n\r\n")) == []


def test_nonascii_records(reader):
    content = '{"t":"café ☃"}\n\n{"t":"日本語"}\n'
    assert list(reader(content)) == [{"t": "café ☃"}, {"t": "日本語"}]


def test_records_surrounded_by_whitespace(reader):
    assert list(reader('  {"a":1}  \n\t[1,2]\t\n')) == [{"a": 1}, [1, 2]]


def test_no_trailing_newline_last_record(reader):
    assert list(reader('{"a":1}\n{"a":2}')) == [{"a": 1}, {"a": 2}]


# ---- skip behaviour ----

def test_skip_leaves_out_broken_keeps_order(reader):
    content = '{"a":1}\nbad\n\n{"a":2}\n{oops\n0\n'
    assert list(reader(content, skip=True)) == [{"a": 1}, {"a": 2}, 0]


def test_skip_all_broken(reader):
    assert list(reader("bad\nworse\n\n", skip=True)) == []


def test_skip_false_explicit_raises(reader):
    assert error_of(reader, 'bad\n', skip=False) == "Invalid JSON on line 1: bad"


def test_skip_keeps_falsy_values(reader):
    content = '0\nbad\nfalse\nnull\n""\n{}\n[]\n'
    assert list(reader(content, skip=True)) == [0, False, None, "", {}, []]


def test_blank_lines_skipped_with_and_without_skip(reader):
    content = '\n{"a":1}\n\n \n{"a":2}\n'
    assert list(reader(content)) == list(reader(content, skip=True))
    assert list(reader(content)) == [{"a": 1}, {"a": 2}]


# ---- records before error are yielded first ----

def test_records_yielded_before_error(reader):
    it = iter(reader('{"a":1}\n\n{"a":2}\nbad\n{"a":3}\n'))
    assert next(it) == {"a": 1}
    assert next(it) == {"a": 2}
    with pytest.raises(ValueError) as e:
        next(it)
    assert str(e.value) == "Invalid JSON on line 4: bad"


# ---- larger input ----

def test_large_input_error_line(reader):
    parts = []
    for i in range(20000):
        parts.append('{"i":%d}' % i)
        if i % 3 == 0:
            parts.append("")
    # count position of the broken line
    parts.insert(15000, "broken é")
    content = "\n".join(parts) + "\n"
    expected = 15001
    assert error_of(reader, content) == "Invalid JSON on line %d: broken é" % expected


def test_large_input_skip(reader):
    parts = []
    expected = []
    for i in range(10000):
        if i % 7 == 0:
            parts.append("bad %d" % i)
        elif i % 5 == 0:
            parts.append("")
        else:
            parts.append('{"i":%d}' % i)
            expected.append({"i": i})
    content = "\n".join(parts) + "\n"
    assert list(reader(content, skip=True)) == expected


# ---- unchanged: file reading APIs ----

def test_plain_file_pathlib_and_str(tmp_path):
    p = tmp_path / "x.jsonl"
    p.write_text('{"a":1}\n\n{"a":2}\n', encoding="utf8")
    assert list(read_jsonl(p)) == list(read_jsonl(str(p))) == [{"a": 1}, {"a": 2}]


def test_gzip_roundtrip_with_writer(tmp_path):
    from srsly._json_api import write_gzip_jsonl, write_jsonl

    data = [{"a": 1}, 0, None, "é", [], {}]
    p = tmp_path / "w.jsonl.gz"
    write_gzip_jsonl(p, data)
    assert list(read_gzip_jsonl(p)) == data
    q = tmp_path / "w.jsonl"
    write_jsonl(q, data)
    assert list(read_jsonl(q)) == data
