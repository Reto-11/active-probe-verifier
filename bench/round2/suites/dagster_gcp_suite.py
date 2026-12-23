import random
from datetime import datetime

import pytest
from dagster._core.definitions.partitions.utils import TimeWindow
from dagster._core.storage.db_io_manager import TablePartitionDimension, TableSlice
from dagster_gcp.bigquery.io_manager import BigQueryClient, _get_cleanup_statement

SELECT_PREFIX = "SELECT * FROM `db.schema1.table1` WHERE\n"
DELETE_PREFIX = "DELETE FROM `db.schema1.table1` WHERE\n"

_SIMPLE_ESCAPES = {
    "a": 0x07,
    "b": 0x08,
    "f": 0x0C,
    "n": 0x0A,
    "r": 0x0D,
    "t": 0x09,
    "v": 0x0B,
    "\\": 0x5C,
    "?": 0x3F,
    '"': 0x22,
    "'": 0x27,
    "`": 0x60,
}
_HEX = "0123456789abcdefABCDEF"


def parse_literal(s, i):
    """Parse one GoogleSQL single-quoted string literal starting at s[i]."""
    if i >= len(s) or s[i] != "'":
        raise ValueError(f"expected opening quote at {i}")
    i += 1
    buf = bytearray()
    while True:
        if i >= len(s):
            raise ValueError("unterminated literal")
        c = s[i]
        if c == "'":
            i += 1
            break
        if c in "\n\r":
            raise ValueError("raw line break inside quoted literal")
        if c == "\\":
            i += 1
            if i >= len(s):
                raise ValueError("dangling backslash")
            e = s[i]
            if e in _SIMPLE_ESCAPES:
                buf.append(_SIMPLE_ESCAPES[e])
                i += 1
            elif e in "xX":
                h = s[i + 1 : i + 3]
                if len(h) != 2 or any(ch not in _HEX for ch in h):
                    raise ValueError("bad hex escape")
                buf.append(int(h, 16))
                i += 3
            elif e in "01234567":
                o = s[i : i + 3]
                if len(o) != 3 or any(ch not in "01234567" for ch in o):
                    raise ValueError("bad octal escape")
                v = int(o, 8)
                if v > 255:
                    raise ValueError("octal out of range")
                buf.append(v)
                i += 3
            elif e in "uU":
                n = 4 if e == "u" else 8
                h = s[i + 1 : i + 1 + n]
                if len(h) != n or any(ch not in _HEX for ch in h):
                    raise ValueError("bad unicode escape")
                v = int(h, 16)
                if v > 0x10FFFF or 0xD800 <= v <= 0xDFFF:
                    raise ValueError("bad code point")
                buf += chr(v).encode("utf-8")
                i += 1 + n
            else:
                raise ValueError(f"invalid escape \\{e}")
        else:
            buf += c.encode("utf-8")
            i += 1
    return bytes(buf).decode("utf-8"), i


def parse_in_clause(text, pos, expr):
    head = f"{expr} in ("
    if not text.startswith(head, pos):
        raise ValueError(f"expected {head!r} at {pos}: {text[pos:pos+40]!r}")
    pos += len(head)
    out = []
    if text[pos] == ")":
        return out, pos + 1
    while True:
        val, pos = parse_literal(text, pos)
        out.append(val)
        if text.startswith(", ", pos):
            pos += 2
            continue
        if text.startswith(")", pos):
            return out, pos + 1
        raise ValueError(f"unexpected text after literal: {text[pos:pos+40]!r}")


def tw_clause(expr, tw):
    s, e = tw
    return (
        f"{expr} >= '{s.strftime('%Y-%m-%d %H:%M:%S')}' AND "
        f"{expr} < '{e.strftime('%Y-%m-%d %H:%M:%S')}'"
    )


def parse_where(sql, prefix, dims):
    assert sql.startswith(prefix), sql[:80]
    pos = len(prefix)
    result = []
    for k, d in enumerate(dims):
        if k:
            assert sql.startswith(" AND\n", pos), sql[pos : pos + 30]
            pos += 5
        if isinstance(d.partitions, TimeWindow):
            exp = tw_clause(d.partition_expr, d.partitions)
            assert sql.startswith(exp, pos)
            pos += len(exp)
            result.append(None)
        else:
            vals, pos = parse_in_clause(sql, pos, d.partition_expr)
            result.append(vals)
    assert pos == len(sql), f"trailing text: {sql[pos:pos+40]!r}"
    return result


def make_slice(dims, columns=None):
    return TableSlice(
        database="db",
        schema="schema1",
        table="table1",
        partition_dimensions=dims,
        columns=columns,
    )


def select_sql(dims, columns=None):
    return BigQueryClient.get_select_statement(make_slice(dims, columns))


def delete_sql(dims):
    return _get_cleanup_statement(make_slice(dims))


def static(expr, keys):
    return TablePartitionDimension(partition_expr=expr, partitions=list(keys))


def roundtrip_both(dims):
    expected = [list(d.partitions) if not isinstance(d.partitions, TimeWindow) else None for d in dims]
    assert parse_where(select_sql(dims), SELECT_PREFIX, dims) == expected
    assert parse_where(delete_sql(dims), DELETE_PREFIX, dims) == expected


TRICKY_KEYS = [
    "O'Brien",
    "'",
    "''",
    "'''",
    "'x'",
    "'leading",
    "trailing'",
    '"',
    '""',
    'say "hi"',
    "mix ' and \"",
    "\\",
    "\\\\",
    "a\\b",
    "\\n",
    "\\t",
    "\\'",
    "\\\\'",
    "'\\",
    "\\x27",
    "\\u0027",
    "\\047",
    "\\U00000027",
    "C:\\Users\\new\\table",
    "\\\\server\\share\\file",
    "line\nbreak",
    "a\rb",
    "\r\n",
    "\n",
    "\r",
    "\n\n\n",
    "\\\n",
    "\t",
    "tab\there",
    "\x00",
    "a\x00b",
    "\x01\x02\x03",
    "\x07\x08\x0b\x0c",
    "\x1b[0m",
    "\x1f",
    "\x7f",
    "\x85",
    "\u2028\u2029",
    "a'b\"c\\d\ne\rf\tg",
    "`backtick`",
    "?",
    "') OR 1=1 --",
    "'); DROP TABLE t; --",
    "a, b",
    "x', 'y",
    "ünï'cødé \\ 😀\n",
    "😀'😀",
    "",
]


@pytest.mark.parametrize("key", TRICKY_KEYS)
def test_single_key_roundtrip_select_and_delete(key):
    roundtrip_both([static("my_col", [key])])


def test_reported_case_select():
    sql = select_sql([static("my_col", ["O'Brien"])])
    assert parse_where(sql, SELECT_PREFIX, [static("my_col", ["O'Brien"])]) == [["O'Brien"]]
    assert "'O''Brien'" not in sql


def test_reported_case_delete():
    dims = [static("my_col", ["O'Brien"])]
    sql = delete_sql(dims)
    assert parse_where(sql, DELETE_PREFIX, dims) == [["O'Brien"]]


@pytest.mark.parametrize("code", list(range(0, 128)))
def test_every_ascii_char_alone_and_embedded(code):
    ch = chr(code)
    keys = [ch, f"a{ch}b", f"{ch}{ch}", f"'{ch}'", f"\\{ch}", f"{ch}\\"]
    roundtrip_both([static("c", keys)])


def test_backslash_n_is_not_a_newline():
    keys = ["\\n", "\n"]
    dims = [static("c", keys)]
    got = parse_where(select_sql(dims), SELECT_PREFIX, dims)[0]
    assert got == ["\\n", "\n"]
    assert got[0] != got[1]
    assert len(got[0]) == 2


def test_no_raw_line_breaks_inside_literals():
    dims = [static("c", ["a\nb", "c\rd", "\r\n"])]
    sql = select_sql(dims)
    body = sql[len(SELECT_PREFIX) :]
    assert "\n" not in body and "\r" not in body
    sql = delete_sql(dims)
    body = sql[len(DELETE_PREFIX) :]
    assert "\n" not in body and "\r" not in body


def test_multiple_keys_order_and_duplicates_preserved():
    keys = ["b'", "a\\", "b'", "c\n", "a\\", "plain"]
    roundtrip_both([static("c", keys)])


def test_literal_shape_is_single_quoted_in_list():
    keys = ["O'Brien", "plain", 'q"q']
    sql = select_sql([static("c", keys)])
    body = sql[len(SELECT_PREFIX) :]
    assert body.startswith("c in ('")
    assert body.endswith("')")


def test_two_static_dimensions_joined_by_and():
    dims = [
        static("a", ["x'y", "z\\"]),
        static("b", ["line\nbreak", '"q"']),
    ]
    roundtrip_both(dims)
    assert select_sql(dims).count(" AND\n") == 1


def test_three_static_dimensions():
    dims = [static("a", ["'"]), static("b", ["\\"]), static("c", ["\n\t"])]
    roundtrip_both(dims)


def test_static_and_time_window_select():
    tw = TimeWindow(datetime(2020, 1, 1), datetime(2020, 1, 2))
    dims = [
        static("cust", ["O'Brien", "C:\\new"]),
        TablePartitionDimension(partition_expr="ts", partitions=tw),
    ]
    roundtrip_both(dims)


def test_time_window_first_then_static():
    tw = TimeWindow(datetime(2021, 5, 6, 7, 8, 9), datetime(2021, 5, 7))
    dims = [
        TablePartitionDimension(partition_expr="ts", partitions=tw),
        static("cust", ["it's\n"]),
    ]
    roundtrip_both(dims)


def test_static_between_time_windows_not_needed_but_two_static_one_window():
    tw = TimeWindow(datetime(2022, 1, 1), datetime(2022, 2, 1))
    dims = [
        static("a", ["'"]),
        TablePartitionDimension(partition_expr="ts", partitions=tw),
        static("b", ["\\'"]),
    ]
    roundtrip_both(dims)


def test_select_with_columns_and_special_keys():
    dims = [static("c", ["O'Brien"])]
    sql = select_sql(dims, columns=["a", "b"])
    prefix = "SELECT a, b FROM `db.schema1.table1` WHERE\n"
    assert parse_where(sql, prefix, dims) == [["O'Brien"]]


def test_delete_via_client_uses_escaped_statement():
    from unittest.mock import MagicMock

    dims = [static("c", ["O'Brien", "a\\nb", "x\ny"])]
    conn = MagicMock()
    BigQueryClient.delete_table_slice(MagicMock(), make_slice(dims), conn)
    assert conn.query.call_count == 1
    sql = conn.query.call_args[0][0]
    assert parse_where(sql, DELETE_PREFIX, dims) == [["O'Brien", "a\\nb", "x\ny"]]


def test_partition_expr_with_quotes_unchanged():
    expr = "JSON_VALUE(payload, '$.name')"
    dims = [static(expr, ["O'Brien", "plain"])]
    sql = select_sql(dims)
    assert sql.startswith(SELECT_PREFIX + expr + " in (")
    assert parse_where(sql, SELECT_PREFIX, dims) == [["O'Brien", "plain"]]
    sql = delete_sql(dims)
    assert sql.startswith(DELETE_PREFIX + expr + " in (")


def test_partition_expr_with_quotes_and_backslash_unchanged_plain_keys():
    expr = "REGEXP_EXTRACT(c, r'a\\d+\"')"
    sql = select_sql([static(expr, ["a", "b"])])
    assert sql == f"{SELECT_PREFIX}{expr} in ('a', 'b')"


# ---- unchanged behaviour ----


def test_plain_keys_exact_select():
    sql = select_sql([static("my_col", ["a", "b", "c"])])
    assert sql == "SELECT * FROM `db.schema1.table1` WHERE\nmy_col in ('a', 'b', 'c')"


def test_plain_keys_exact_delete():
    sql = delete_sql([static("my_col", ["a", "b"])])
    assert sql == "DELETE FROM `db.schema1.table1` WHERE\nmy_col in ('a', 'b')"


def test_plain_punctuation_unicode_emoji_unchanged():
    keys = [
        "with space",
        "  leading and trailing  ",
        "a-b_c.d/e:f;g,h",
        "!@#$%^&*()+=[]{}|<>~",
        "café",
        "naïve Ünïcödé",
        "日本語",
        "😀🎉",
        "100%",
        "a?b",
        "`tick`",
    ]
    expected = "my_col in (" + ", ".join(f"'{k}'" for k in keys) + ")"
    assert select_sql([static("my_col", keys)]) == SELECT_PREFIX + expected
    assert delete_sql([static("my_col", keys)]) == DELETE_PREFIX + expected


def test_plain_multi_static_exact():
    dims = [static("a", ["x", "y"]), static("b", ["z"])]
    assert select_sql(dims) == SELECT_PREFIX + "a in ('x', 'y') AND\nb in ('z')"
    assert delete_sql(dims) == DELETE_PREFIX + "a in ('x', 'y') AND\nb in ('z')"


def test_time_window_exact_unchanged():
    tw = TimeWindow(datetime(2020, 1, 1), datetime(2020, 1, 2, 3, 4, 5))
    dims = [TablePartitionDimension(partition_expr="ts", partitions=tw)]
    expected = "ts >= '2020-01-01 00:00:00' AND ts < '2020-01-02 03:04:05'"
    assert select_sql(dims) == SELECT_PREFIX + expected
    assert delete_sql(dims) == DELETE_PREFIX + expected


def test_static_plus_time_window_exact_unchanged():
    tw = TimeWindow(datetime(2020, 1, 1), datetime(2020, 1, 2))
    dims = [
        static("cust", ["acme", "globex"]),
        TablePartitionDimension(partition_expr="ts", partitions=tw),
    ]
    expected = (
        "cust in ('acme', 'globex') AND\n"
        "ts >= '2020-01-01 00:00:00' AND ts < '2020-01-02 00:00:00'"
    )
    assert select_sql(dims) == SELECT_PREFIX + expected
    assert delete_sql(dims) == DELETE_PREFIX + expected


def test_unpartitioned_select_unchanged():
    sql = BigQueryClient.get_select_statement(make_slice([]))
    assert sql == "SELECT * FROM `db.schema1.table1`"


def test_unpartitioned_select_with_columns_unchanged():
    sql = BigQueryClient.get_select_statement(make_slice([], columns=["a", "b"]))
    assert sql == "SELECT a, b FROM `db.schema1.table1`"


def test_unpartitioned_cleanup_unchanged():
    assert _get_cleanup_statement(make_slice([])) == "TRUNCATE TABLE `db.schema1.table1`"


def test_partitioned_select_with_columns_prefix_unchanged():
    sql = select_sql([static("c", ["a"])], columns=["x", "y"])
    assert sql == "SELECT x, y FROM `db.schema1.table1` WHERE\nc in ('a')"


# ---- larger / randomized ----


def test_many_keys_roundtrip():
    keys = [f"cust'{i}\\{i}\n{i}" if i % 3 == 0 else f"plain {i}" for i in range(3000)]
    roundtrip_both([static("c", keys)])


def test_very_long_key_with_special_chars():
    key = ("a'b\"c\\d\ne\rf\tg" * 8000) + "'"
    roundtrip_both([static("c", [key])])


def test_long_run_of_backslashes_and_quotes():
    keys = ["\\" * 1001, "'" * 1001, "\\'" * 500, "'\\" * 500]
    roundtrip_both([static("c", keys)])


def test_randomized_keys_roundtrip():
    rng = random.Random(20240607)
    alphabet = [
        "'", '"', "\\", "\n", "\r", "\t", "n", "x", "u", "0", "7", "a", " ",
        "\x00", "\x1f", "\x7f", "é", "😀", "`", "?", ",", ")", "(", "U", "r", "b",
    ]
    keys = []
    for _ in range(600):
        n = rng.randint(0, 14)
        keys.append("".join(rng.choice(alphabet) for _ in range(n)))
    # split across calls and dimensions
    roundtrip_both([static("c", keys[:300])])
    roundtrip_both([static("a", keys[300:450]), static("b", keys[450:])])


def test_all_pairs_of_special_characters():
    specials = ["'", '"', "\\", "\n", "\r", "\t", "\x00", "n", "x", "0"]
    keys = [a + b for a in specials for b in specials]
    keys += [a + b + c for a in specials[:4] for b in specials[:4] for c in specials[:4]]
    roundtrip_both([static("c", keys)])
