import gzip

import pytest

from srsly._json_api import read_gzip_jsonl, read_jsonl


def test_s2_gzip_message_matches_plain_with_unicode_space(tmp_path):
    content = '{"id":1}\nbad\u3000\n'
    plain = tmp_path / "data.jsonl"
    plain.write_bytes(content.encode("utf8"))
    gz = tmp_path / "data.jsonl.gz"
    with gzip.open(gz, "wb") as f:
        f.write(content.encode("utf8"))
    with pytest.raises(ValueError) as plain_exc:
        list(read_jsonl(plain))
    with pytest.raises(ValueError) as gz_exc:
        list(read_gzip_jsonl(gz))
    assert str(gz_exc.value).startswith("Invalid JSON on line 2: bad")
    assert str(gz_exc.value) == str(plain_exc.value)
