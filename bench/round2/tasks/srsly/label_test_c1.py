import gzip
import json

from srsly._json_api import read_gzip_jsonl, read_jsonl


def test_s5_gzip_long_valid_line_is_yielded_as_record(tmp_path):
    record = {"t": "x" * 2000000}
    content = json.dumps(record) + "\n"

    plain = tmp_path / "data.jsonl"
    plain.write_text(content, encoding="utf8")
    gz = tmp_path / "data.jsonl.gz"
    with gzip.open(gz, "wb") as f:
        f.write(content.encode("utf8"))

    gz_records = list(read_gzip_jsonl(gz))
    assert gz_records == [record]
    assert gz_records == list(read_jsonl(plain))
