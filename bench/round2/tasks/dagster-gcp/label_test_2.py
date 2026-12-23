import random
import types
from datetime import datetime

import pytest
from dagster._core.definitions.partitions.utils import TimeWindow
from dagster._core.storage.db_io_manager import TablePartitionDimension, TableSlice
from dagster_gcp.bigquery.io_manager import BigQueryClient

SELECT_HEAD = "SELECT * FROM `db.schema1.table1` WHERE\n"
DELETE_HEAD = "DELETE FROM `db.schema1.table1` WHERE\n"

# GoogleSQL escape sequences valid inside a quoted STRING literal.
_SIMPLE = {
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
_HEX = set("0123456789abcdefABCDEF")
_OCT = set("01234567")


def _read_literal(sql, i):
    """Decode one single-quoted GoogleSQL string literal starting at index i."""
    assert sql[i : i + 1] == "'", f"expected a single-quoted literal at {i}: {sql!r}"
    i += 1
    out = []
    while True:
        assert i < len(sql), f"unterminated literal: {sql!r}"
        c = sql[i]
        if c == "'":
            return "".join(out), i + 1
        assert c not in "\n\r", f"raw line break inside literal: {sql!r}"
        if c != "\\":
            out.append(c)
            i += 1
            continue
        e = sql[i + 1 : i + 2]
        if e and e in _SIMPLE:
            out.append(_SIMPLE[e])
            i += 2
        elif e in ("x", "X"):
            h = sql[i + 2 : i + 4]
            assert len(h) == 2 and set(h) <= _HEX, f"bad hex escape: {sql!r}"
            out.append(chr(int(h, 16)))
            i += 4
        elif e and e in _OCT:
            o = sql[i + 1 : i + 4]
            assert len(o) == 3 and set(o) <= _OCT and int(o, 8) <= 0o377, (
                f"bad octal escape: {sql!r}"
            )
            out.append(chr(int(o, 8)))
            i += 4
        elif e in ("u", "U"):
            n = 4 if e == "u" else 8
            h = sql[i + 2 : i + 2 + n]
            assert len(h) == n and set(h) <= _HEX, f"bad unicode escape: {sql!r}"
            cp = int(h, 16)
            assert cp <= 0x10FFFF and not (0xD800 <= cp <= 0xDFFF), f"bad code point: {sql!r}"
            out.append(chr(cp))
            i += 2 + n
        else:
            raise AssertionError(f"invalid escape sequence at {i}: {sql!r}")


def _check_where(sql, head, dims):
    assert sql.startswith(head), sql
    pos = len(head)
    for idx, dim in enumerate(dims):
        if idx:
            assert sql.startswith(" AND\n", pos), sql
            pos += len(" AND\n")
        if isinstance(dim.partitions, TimeWindow):
            start, end = dim.partitions
            fmt = "%Y-%m-%d %H:%M:%S"
            text = (
                f"{dim.partition_expr} >= '{start.strftime(fmt)}' AND "
                f"{dim.partition_expr} < '{end.strftime(fmt)}'"
            )
            assert sql.startswith(text, pos), sql
            pos += len(text)
            continue
        opener = f"{dim.partition_expr} in ("
        assert sql.startswith(opener, pos), sql
        pos += len(opener)
        keys = []
        while True:
            key, pos = _read_literal(sql, pos)
            keys.append(key)
            if sql.startswith(", ", pos):
                pos += 2
                continue
            assert sql.startswith(")", pos), sql
            pos += 1
            break
        assert keys == list(dim.partitions), (keys, list(dim.partitions), sql)
    assert pos == len(sql), sql


def _slice(dims, columns=None):
    return TableSlice(
        database="db",
        schema="schema1",
        table="table1",
        columns=columns,
        partition_dimensions=dims,
    )


class _Conn:
    def __init__(self):
        self.queries = []

    def query(self, sql):
        self.queries.append(sql)
        return types.SimpleNamespace(result=lambda: None)


def _select(dims, columns=None):
    return BigQueryClient.get_select_statement(_slice(dims, columns))


def _delete(dims):
    conn = _Conn()
    BigQueryClient.delete_table_slice(
        types.SimpleNamespace(resource_config={}), _slice(dims), conn
    )
    assert len(conn.queries) == 1, conn.queries
    return conn.queries[0]


def _check_both(dims):
    _check_where(_select(dims), SELECT_HEAD, dims)
    _check_where(_delete(dims), DELETE_HEAD, dims)


def _static(keys, expr="my_col"):
    return TablePartitionDimension(partition_expr=expr, partitions=list(keys))


WINDOW = TimeWindow(datetime(2023, 1, 1), datetime(2023, 1, 2))
TIME_TEXT = "my_ts >= '2023-01-01 00:00:00' AND my_ts < '2023-01-02 00:00:00'"


def _time(expr="my_ts"):
    return TablePartitionDimension(partition_expr=expr, partitions=WINDOW)


@pytest.mark.parametrize(
    "key",
    ["O'Brien", "'lead", "trail'", "'", "''", "'''", "a''b", "it's 'quoted'", "''x''", "', '", "')"],
)
def test_s1_single_quotes_any_position(key):
    _check_both([_static([key])])


@pytest.mark.parametrize(
    "key",
    ['say "hi"', '"', '""', '"start', 'end"', "'\"'\"mix\"'", '"""'],
)
def test_s1_double_quotes_and_mixed(key):
    _check_both([_static([key])])


@pytest.mark.parametrize(
    "key",
    [
        "C:\\Users\\me",
        "trail\\",
        "trail\\\\",
        "\\",
        "\\\\",
        "\\'",
        "'\\",
        "a\\'b",
        "\\n",
        "\\t",
        "\\x41",
        "\\u0041",
        "\\U00000041",
        "\\101",
        "\\\\n",
        '\\"',
        "x\\\\'y'\\",
    ],
)
def test_s2_backslashes(key):
    _check_both([_static([key])])


def test_s2_backslash_n_is_two_characters():
    sql = _select([_static(["a\\nb"])])
    prefix = SELECT_HEAD + "my_col in ("
    lit, pos = _read_literal(sql, len(prefix))
    assert lit == "a\\nb"
    assert len(lit) == 4 and "\n" not in lit
    assert sql[pos:] == ")"


@pytest.mark.parametrize(
    "key",
    [
        "\n",
        "a\nb",
        "line1\r\nline2",
        "\r",
        "\t",
        "a\tb\t",
        "\f",
        "\v",
        "\b",
        "\a",
        "\x01",
        "\x1b[0m",
        "\x1f",
        "\x7f",
        "\n\n\n",
        "\\\n",
        "'\n'",
    ],
)
def test_s3_control_characters(key):
    _check_both([_static([key])])


def test_s3_no_raw_line_breaks_in_literals():
    dims = [_static(["a\nb", "c\rd", "\r\n"])]
    for sql in (_select(dims), _delete(dims)):
        assert "\r" not in sql
        assert sql.count("\n") == 1, sql


@pytest.mark.parametrize(
    "key",
    ["O'Brien\\\n\t\"", "\\'\n'\\", "C:\\new\\'tab'\t", "\"\r\\\\'\f"],
)
def test_s3_combined_specials(key):
    _check_both([_static([key])])


def test_s4_multiple_keys_in_order_with_repeats():
    _check_both([_static(["b'", "a\\", "c\n", "plain", "b'", "", "\""])])


def test_s4_multiple_static_dimensions():
    _check_both(
        [
            _static(["x'y", "z\\"], expr="col_a"),
            _static(["tab\there", "q\"", "n\n"], expr="col_b"),
        ]
    )


def test_s4_time_window_then_static():
    dims = [_time(), _static(["O'Brien", "C:\\x\n"])]
    _check_both(dims)
    sql = _select(dims)
    assert sql.startswith(SELECT_HEAD + TIME_TEXT + " AND\nmy_col in (")


def test_s4_static_then_time_window():
    dims = [_static(["\\'", "a\rb"]), _time()]
    _check_both(dims)
    assert _delete(dims).endswith(" AND\n" + TIME_TEXT)


def test_s4_static_time_static():
    _check_both(
        [
            _static(["it's"], expr="c1"),
            _time(),
            _static(["back\\slash", "\t"], expr="c2"),
        ]
    )


def test_s4_selected_columns_with_special_keys():
    dims = [_static(["O'Brien", "a\\"])]
    sql = _select(dims, columns=["a", "b"])
    _check_where(sql, "SELECT a, b FROM `db.schema1.table1` WHERE\n", dims)


def test_s4_random_keys_deterministic():
    rng = random.Random(1234)
    alphabet = list("ab'\"\\\n\r\t\f\v\b\a\x01\x1b\x7f ,()nux0`?") + ["\u00e9", "\U0001F600"]
    for _ in range(20):
        dims = []
        for d in range(rng.randint(1, 3)):
            keys = [
                "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 8)))
                for _ in range(rng.randint(1, 15))
            ]
            dims.append(_static(keys, expr=f"c{d}"))
        if rng.random() < 0.5:
            dims.insert(rng.randint(0, len(dims)), _time())
        _check_both(dims)


def test_s4_repeated_calls_are_stable():
    dims = [_static(["O'Brien", "x\n"])]
    first = _select(dims)
    assert _select(dims) == first
    _check_where(first, SELECT_HEAD, dims)
    assert _select([_static(["plain"])]) == SELECT_HEAD + "my_col in ('plain')"


def test_s5_plain_keys_unchanged_select_and_delete():
    dims = [_static(["a", "b", "2023-01-01"])]
    clause = "my_col in ('a', 'b', '2023-01-01')"
    assert _select(dims) == SELECT_HEAD + clause
    assert _delete(dims) == DELETE_HEAD + clause


def test_s5_spaces_punctuation_non_ascii_unchanged():
    keys = ["a b", "caf\u00e9", "\U0001F600", "x-y_z.1/2", "na\u00efve \u65e5\u672c", "(1), [2]; {3}!@#$%^&*+=?<>|~`"]
    dims = [_static(keys)]
    clause = "my_col in (" + ", ".join(f"'{k}'" for k in keys) + ")"
    assert _select(dims) == SELECT_HEAD + clause
    assert _delete(dims) == DELETE_HEAD + clause


def test_s5_empty_key_unchanged():
    dims = [_static([""])]
    assert _select(dims) == SELECT_HEAD + "my_col in ('')"
    assert _delete(dims) == DELETE_HEAD + "my_col in ('')"


def test_s5_partition_expr_with_quotes_written_as_configured():
    expr = "JSON_VALUE(data, '$.k')"
    plain = [_static(["a"], expr=expr)]
    assert _select(plain) == SELECT_HEAD + expr + " in ('a')"
    assert _delete(plain) == DELETE_HEAD + expr + " in ('a')"
    special = [_static(["O'Brien\\"], expr=expr)]
    _check_both(special)
    assert _select(special).startswith(SELECT_HEAD + expr + " in ('")


def test_s5_time_window_only_unchanged():
    dims = [_time()]
    assert _select(dims) == SELECT_HEAD + TIME_TEXT
    assert _delete(dims) == DELETE_HEAD + TIME_TEXT


def test_s5_time_and_plain_static_unchanged():
    dims = [_time(), _static(["a", "b"])]
    expected = TIME_TEXT + " AND\nmy_col in ('a', 'b')"
    assert _select(dims) == SELECT_HEAD + expected
    assert _delete(dims) == DELETE_HEAD + expected
    dims2 = [_static(["x"], expr="c1"), _static(["y z"], expr="c2")]
    assert _select(dims2) == SELECT_HEAD + "c1 in ('x') AND\nc2 in ('y z')"


def test_s5_selected_columns_unchanged():
    dims = [_static(["a"])]
    assert (
        _select(dims, columns=["a", "b"])
        == "SELECT a, b FROM `db.schema1.table1` WHERE\nmy_col in ('a')"
    )


def test_s5_unpartitioned_select_unchanged():
    assert _select([]) == "SELECT * FROM `db.schema1.table1`"
    assert _select([], columns=["a", "b"]) == "SELECT a, b FROM `db.schema1.table1`"
