import gzip

import pytest

from srsly._json_api import read_gzip_jsonl, read_jsonl


def test_read_jsonl_error_line_number_after_blank_line(tmp_path):
    path = tmp_path / "data.jsonl"
    path.write_text('{"id":1}\n\nbad\n', encoding="utf8")
    with pytest.raises(ValueError) as excinfo:
        list(read_jsonl(path))
    assert str(excinfo.value) == "Invalid JSON on line 3: bad"


def test_read_gzip_jsonl_error_shows_text(tmp_path):
    path = tmp_path / "data.jsonl.gz"
    with gzip.open(path, "wb") as f:
        f.write(b'{"id":1}\nbad\n')
    with pytest.raises(ValueError) as excinfo:
        list(read_gzip_jsonl(path))
    assert str(excinfo.value) == "Invalid JSON on line 2: bad"
