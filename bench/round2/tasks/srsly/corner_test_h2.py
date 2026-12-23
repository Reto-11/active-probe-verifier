import gzip

import pytest

from srsly._json_api import read_gzip_jsonl


def test_s2_gzip_text_without_surrounding_whitespace(tmp_path):
    path = tmp_path / "data.jsonl.gz"
    with gzip.open(path, "wb") as f:
        f.write('{"id":1}\n\u3000bad caf\u00e9\u00a0\n'.encode("utf8"))
    with pytest.raises(ValueError) as excinfo:
        list(read_gzip_jsonl(path))
    assert str(excinfo.value) == "Invalid JSON on line 2: bad caf\u00e9"
