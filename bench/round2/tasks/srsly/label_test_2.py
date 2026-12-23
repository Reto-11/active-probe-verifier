import gzip
import io
import itertools
import json
import sys

import pytest

from srsly._json_api import read_gzip_jsonl, read_jsonl

ROUTES = ["plain", "stdin", "gzip"]
_counter = itertools.count()


def _make_gen(route, tmp_path, monkeypatch, content, skip=False, str_path=False):
    data = content.encode("utf8") if isinstance(content, str) else content
    n = next(_counter)
    if route == "plain":
        path = tmp_path / f"data{n}.jsonl"
        path.write_bytes(data)
        p = str(path) if str_path else path
        return read_jsonl(p, skip=skip) if skip else read_jsonl(p)
    if route == "stdin":
        stream = io.TextIOWrapper(io.BytesIO(data), encoding="utf8")
        monkeypatch.setattr(sys, "stdin", stream)
        return read_jsonl("-", skip=skip) if skip else read_jsonl("-")
    path = tmp_path / f"data{n}.jsonl.gz"
    with gzip.open(path, "wb") as f:
        f.write(data)
    p = str(path) if str_path else path
    return read_gzip_jsonl(p, skip=skip) if skip else read_gzip_jsonl(p)


def _run(route, tmp_path, monkeypatch, content, skip=False, str_path=False):
    gen = _make_gen(route, tmp_path, monkeypatch, content, skip=skip, str_path=str_path)
    records = []
    try:
        for rec in gen:
            records.append(rec)
    except ValueError as e:
        return records, str(e)
    return records, None


@pytest.mark.parametrize("route", ROUTES)
def test_s1_issue_example(route, tmp_path, monkeypatch):
    content = '{"id":1}\n\n{"id":2}\ninvalid caf\u00e9\n'
    records, err = _run(route, tmp_path, monkeypatch, content)
    assert records == [{"id": 1}, {"id": 2}]
    assert err == "Invalid JSON on line 4: invalid caf\u00e9"


@pytest.mark.parametrize("route", ROUTES)
def test_s1_whitespace_and_crlf_blank_lines_counted(route, tmp_path, monkeypatch):
    content = '\r\n \t\r\n{"a":1}\r\n\t\n  \nbad\r\n{"b":2}\r\n'
    records, err = _run(route, tmp_path, monkeypatch, content)
    assert records == [{"a": 1}]
    assert err == "Invalid JSON on line 6: bad"


@pytest.mark.parametrize("route", ROUTES)
def test_s1_first_line_broken(route, tmp_path, monkeypatch):
    records, err = _run(route, tmp_path, monkeypatch, 'bad\n{"a":1}\n')
    assert records == []
    assert err == "Invalid JSON on line 1: bad"


@pytest.mark.parametrize("route", ROUTES)
def test_s1_many_lines_and_long_line(route, tmp_path, monkeypatch):
    lines = []
    expected = []
    for i in range(600):
        if i % 7 == 0:
            lines.append(" \t" if i % 2 else "")
        else:
            rec = {"i": i}
            if i == 300:
                rec["long"] = "x" * 70000
            lines.append(json.dumps(rec))
            expected.append(rec)
    lines.append("[1,")
    bad_no = len(lines)
    lines.append('{"after":1}')
    content = "\n".join(lines) + "\n"
    records, err = _run(route, tmp_path, monkeypatch, content)
    assert records == expected
    assert err == f"Invalid JSON on line {bad_no}: [1,"


@pytest.mark.parametrize("route", ROUTES)
def test_s1_last_line_without_newline(route, tmp_path, monkeypatch):
    records, err = _run(route, tmp_path, monkeypatch, '{"a":1}\n\n   bad  ')
    assert records == [{"a": 1}]
    assert err == "Invalid JSON on line 3: bad"


@pytest.mark.parametrize("route", ROUTES)
def test_s2_text_stripped_and_decoded(route, tmp_path, monkeypatch):
    content = '\n  \t{"broken": caf\u00e9 \u00fc  x \t\r\n{"a":1}\n'
    records, err = _run(route, tmp_path, monkeypatch, content)
    assert records == []
    assert err == 'Invalid JSON on line 2: {"broken": caf\u00e9 \u00fc  x'


@pytest.mark.parametrize("route", ROUTES)
def test_s3_blank_lines_skipped_without_skip(route, tmp_path, monkeypatch):
    content = '\n \n\t\r\n{"name":"caf\u00e9"}\r\n\r\n \t \n[1,2]\n\n\t\n'
    records, err = _run(route, tmp_path, monkeypatch, content)
    assert err is None
    assert records == [{"name": "caf\u00e9"}, [1, 2]]
    assert _run(route, tmp_path, monkeypatch, "") == ([], None)
    assert _run(route, tmp_path, monkeypatch, "\n\r\n \t\n  ") == ([], None)


@pytest.mark.parametrize("route", ROUTES)
def test_s3_blank_lines_skipped_with_skip(route, tmp_path, monkeypatch):
    content = '\t\n{"a":1}\n\r\n  \r\n2\n \t \n'
    records, err = _run(route, tmp_path, monkeypatch, content, skip=True)
    assert err is None
    assert records == [{"a": 1}, 2]
    assert _run(route, tmp_path, monkeypatch, "\n\n \t\r\n", skip=True) == ([], None)


@pytest.mark.parametrize("route", ROUTES)
def test_s4_skip_leaves_out_broken_lines(route, tmp_path, monkeypatch):
    content = 'bad\n{"a":1}\nbad\n\n2\n{\n  \n[1,\r\n"x"\r\ninvalid caf\u00e9\n{"z":[3]}'
    records, err = _run(route, tmp_path, monkeypatch, content, skip=True)
    assert err is None
    assert records == [{"a": 1}, 2, "x", {"z": [3]}]


@pytest.mark.parametrize("route", ROUTES)
def test_s5_falsy_values_are_records(route, tmp_path, monkeypatch):
    content = '0\n\nfalse\nnull\n \n""\n{}\n[]\nbad\n0\n'
    expected = [0, False, None, "", {}, []]
    records, err = _run(route, tmp_path, monkeypatch, content)
    assert records == expected
    assert [type(r) for r in records] == [type(r) for r in expected]
    assert err == "Invalid JSON on line 9: bad"
    records, err = _run(route, tmp_path, monkeypatch, content, skip=True)
    assert err is None
    assert records == expected + [0]
    assert [type(r) for r in records] == [type(r) for r in expected + [0]]


@pytest.mark.parametrize("route", ROUTES)
def test_s5_records_yielded_before_error(route, tmp_path, monkeypatch):
    content = '{"a":1}\n\n[2]\n\t\n{\n{"c":3}\n'
    gen = _make_gen(route, tmp_path, monkeypatch, content)
    assert next(gen) == {"a": 1}
    assert next(gen) == [2]
    with pytest.raises(ValueError) as excinfo:
        next(gen)
    assert str(excinfo.value) == "Invalid JSON on line 5: {"


@pytest.mark.parametrize("route", ROUTES)
def test_s1_repeated_reads_consistent(route, tmp_path, monkeypatch):
    content_a = '{"a":1}\n\nbad\n'
    content_b = '\n\n\n{"b":1}\nworse\n'
    first = _run(route, tmp_path, monkeypatch, content_a)
    second = _run(route, tmp_path, monkeypatch, content_a)
    assert first == second == ([{"a": 1}], "Invalid JSON on line 3: bad")
    assert _run(route, tmp_path, monkeypatch, content_b) == (
        [{"b": 1}],
        "Invalid JSON on line 5: worse",
    )
    assert _run(route, tmp_path, monkeypatch, content_a, skip=True) == ([{"a": 1}], None)
    assert _run(route, tmp_path, monkeypatch, content_a) == first


def test_s2_routes_agree(tmp_path, monkeypatch):
    content = ' {"k":"\u00fcml\u00e4ut"} \r\n\n\t\n0\r\n  oops caf\u00e9\t\r\n1\n'
    results = [_run(r, tmp_path, monkeypatch, content) for r in ROUTES]
    assert results[0] == results[1] == results[2]
    assert results[0] == ([{"k": "\u00fcml\u00e4ut"}, 0], "Invalid JSON on line 5: oops caf\u00e9")
    skipped = [_run(r, tmp_path, monkeypatch, content, skip=True) for r in ROUTES]
    assert skipped[0] == skipped[1] == skipped[2] == ([{"k": "\u00fcml\u00e4ut"}, 0, 1], None)


def test_s2_string_paths(tmp_path, monkeypatch):
    content = '\n{"a":1}\nbad caf\u00e9 \n'
    for route in ("plain", "gzip"):
        assert _run(route, tmp_path, monkeypatch, content, str_path=True) == (
            [{"a": 1}],
            "Invalid JSON on line 3: bad caf\u00e9",
        )
