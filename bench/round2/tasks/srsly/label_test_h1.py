import gzip
import io

import pytest

from srsly._json_api import read_gzip_jsonl


def test_s2_gzip_text_is_utf8_under_non_utf8_locale(tmp_path, monkeypatch):
    path = tmp_path / "data.jsonl.gz"
    with gzip.open(path, "wb") as f:
        f.write('{"id":1}\ninvalid caf\u00e9\n'.encode("utf8"))

    real_wrapper = io.TextIOWrapper

    def fake_text_encoding(encoding, stacklevel=2):
        return "locale" if encoding is None else encoding

    def fake_wrapper(buffer, encoding=None, *args, **kwargs):
        # Simulate a machine whose locale encoding is cp1252 (e.g. Windows)
        if encoding is None or encoding == "locale":
            encoding = "cp1252"
        return real_wrapper(buffer, encoding, *args, **kwargs)

    monkeypatch.setattr(io, "text_encoding", fake_text_encoding, raising=False)
    monkeypatch.setattr(io, "TextIOWrapper", fake_wrapper)
    with pytest.raises(ValueError) as excinfo:
        list(read_gzip_jsonl(path))
    assert str(excinfo.value) == "Invalid JSON on line 2: invalid caf\u00e9"
