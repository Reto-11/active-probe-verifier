import gzip

import pytest

from srsly._json_api import read_gzip_jsonl, read_jsonl


def test_s2_gzip_error_text_strips_unicode_whitespace(tmp_path):
    content = '{"id":1}\ninvalid caf\u00e9\u00a0\n'
    expected = "Invalid JSON on line 2: invalid caf\u00e9"

    plain = tmp_path / "data.jsonl"
    plain.write_bytes(content.encode("utf8"))
    with pytest.raises(ValueError) as plain_error:
        list(read_jsonl(plain))
    assert str(plain_error.value) == expected

    zipped = tmp_path / "data.jsonl.gz"
    with gzip.open(zipped, "wb") as f:
        f.write(content.encode("utf8"))
    with pytest.raises(ValueError) as gzip_error:
        list(read_gzip_jsonl(zipped))
    assert str(gzip_error.value) == expected
