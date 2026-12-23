from dagster._core.storage.db_io_manager import TablePartitionDimension, TableSlice
from dagster_gcp.bigquery.io_manager import BigQueryClient

_SIMPLE_ESCAPES = {
    "a": "\a",
    "b": "\b",
    "f": "\f",
    "n": "\n",
    "r": "\r",
    "t": "\t",
    "v": "\v",
    "\\": "\\",
    "?": "?",
    '"': '"',
    "'": "'",
    "`": "`",
}


def _parse_single_quoted_literal(text, pos):
    """Parse a GoogleSQL single-quoted string literal starting at text[pos].

    Returns (decoded_value, position_after_closing_quote).
    """
    assert text[pos] == "'", f"expected opening quote at {pos}: {text!r}"
    pos += 1
    out = []
    while True:
        assert pos < len(text), f"unterminated literal: {text!r}"
        ch = text[pos]
        if ch == "'":
            return "".join(out), pos + 1
        assert ch not in "\n\r", f"raw line break inside literal: {text!r}"
        if ch != "\\":
            out.append(ch)
            pos += 1
            continue
        pos += 1
        assert pos < len(text), f"dangling backslash: {text!r}"
        esc = text[pos]
        if esc in _SIMPLE_ESCAPES:
            out.append(_SIMPLE_ESCAPES[esc])
            pos += 1
        elif esc in "xX":
            digits = text[pos + 1 : pos + 3]
            assert len(digits) == 2 and all(c in "0123456789abcdefABCDEF" for c in digits)
            out.append(chr(int(digits, 16)))
            pos += 3
        elif esc == "u":
            digits = text[pos + 1 : pos + 5]
            assert len(digits) == 4 and all(c in "0123456789abcdefABCDEF" for c in digits)
            out.append(chr(int(digits, 16)))
            pos += 5
        elif esc == "U":
            digits = text[pos + 1 : pos + 9]
            assert len(digits) == 8 and all(c in "0123456789abcdefABCDEF" for c in digits)
            out.append(chr(int(digits, 16)))
            pos += 9
        elif esc in "01234567":
            digits = text[pos : pos + 3]
            assert len(digits) == 3 and all(c in "01234567" for c in digits)
            out.append(chr(int(digits, 8)))
            pos += 3
        else:
            raise AssertionError(f"invalid escape \\{esc} in {text!r}")


def test_s1_many_single_quotes_in_one_key():
    key = "'" * 65
    sql = BigQueryClient.get_select_statement(
        TableSlice(
            database="db",
            schema="schema1",
            table="table1",
            partition_dimensions=[
                TablePartitionDimension(partition_expr="my_col", partitions=[key])
            ],
        )
    )
    prefix = "SELECT * FROM `db.schema1.table1` WHERE\nmy_col in ("
    assert sql.startswith(prefix)
    value, end = _parse_single_quoted_literal(sql, len(prefix))
    assert sql[end:] == ")", f"unexpected text after literal: {sql[end:]!r}"
    assert value == key
