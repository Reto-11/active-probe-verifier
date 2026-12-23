# Wrong line number and `b'...'` text in "Invalid JSON on line N" errors when reading JSONL

When a `.jsonl` file contains a broken line, the error from `read_jsonl` often points at the wrong line. With gzipped files the message is also hard to read, and blank lines cause trouble of their own.

```python
import gzip
from pathlib import Path
from srsly._json_api import read_jsonl, read_gzip_jsonl

content = '{"id":1}\n\n{"id":2}\ninvalid café\n'

Path("data.jsonl").write_text(content, encoding="utf8")
list(read_jsonl("data.jsonl"))
# ValueError: Invalid JSON on line 3: invalid café     <- it is on line 4

with gzip.open("data.jsonl.gz", "wb") as f:
    f.write(content.encode("utf8"))
list(read_gzip_jsonl("data.jsonl.gz"))
# ValueError: Invalid JSON on line 2: b''              <- that line is just blank
```

If I remove the blank line from the gzipped file, the broken line is shown as `b'invalid caf\xc3\xa9'` instead of its text.

## Expected behaviour

Reading the same UTF-8 content should give the same records and the same error whether it comes from a plain file, from standard input (`read_jsonl("-")`) or from a gzipped file.

The error is a `ValueError` with the message `Invalid JSON on line N: TEXT`. `N` is the position of the broken line in the input as a text editor would show it: the first line is 1 and every line counts, whatever it contains. `TEXT` is the line's actual text, without surrounding whitespace, as already shown for plain files.

As documented, blank lines are always skipped, with or without `skip=True`. A line is blank if it is empty or has only spaces, tabs and its line ending (`\n` or `\r\n`).

Everything else should stay as it is. `skip=True` still leaves out broken lines without raising and returns all the other records in order. Without it, records before the broken line are still yielded before the error is raised. Every valid JSON value on a line is a record, including `0`, `false`, `null`, `""`, `{}` and `[]`.
