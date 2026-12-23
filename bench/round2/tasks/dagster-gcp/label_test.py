import re
from datetime import datetime
from types import SimpleNamespace

import pytest
from dagster import TimeWindow
from dagster._core.storage.db_io_manager import TablePartitionDimension, TableSlice
from dagster_gcp.bigquery.io_manager import BigQueryClient

BS = chr(92)  # a single backslash

SIMPLE_ESCAPES = {
    "a": chr(7),
    "b": chr(8),
    "t": chr(9),
    "n": chr(10),
    "v": chr(11),
    "f": chr(12),
    "r": chr(13),
    BS: BS,
    "?": "?",
    '"': '"',
    "'": "'",
    "`": "`",
}
NUMERIC_ESCAPE = re.compile(
    "([0-3][0-7]{2})|[xX]([0-9a-fA-F]{2})|u([0-9a-fA-F]{4})|U([0-9a-fA-F]{8})"
)

HEADS = {
    "select": "SELECT * FROM `db.schema1.table1` WHERE\n",
    "delete": "DELETE FROM `db.schema1.table1` WHERE\n",
}
PATHS = ["select", "delete"]

WINDOW = TimeWindow(datetime(2020, 1, 2), datetime(2020, 2, 3))
WINDOW_SQL = "ts >= '2020-01-02 00:00:00' AND ts < '2020-02-03 00:00:00'"


class FakeConnection:
    def __init__(self):
        self.statements = []

    def query(self, sql, *args, **kwargs):
        self.statements.append(sql)
        return SimpleNamespace(result=lambda *a, **k: None)


def dim(partitions, expr="my_col"):
    return TablePartitionDimension(partition_expr=expr, partitions=partitions)


def statement(path, dims, columns=None):
    table_slice = TableSlice(
        database="db",
        schema="schema1",
        table="table1",
        partition_dimensions=dims,
        columns=columns,
    )
    if path == "select":
        return BigQueryClient.get_select_statement(table_slice)
    connection = FakeConnection()
    context = SimpleNamespace(resource_config={})
    BigQueryClient.delete_table_slice(context, table_slice, connection)
    assert len(connection.statements) == 1
    return connection.statements[0]


def where(path, dims):
    sql = statement(path, dims)
    assert sql.startswith(HEADS[path])
    return sql[len(HEADS[path]) :]


def read_literal(sql, i):
    """Read a single-quoted BigQuery literal at i; return its value and the end position."""
    assert sql[i : i + 1] == "'", f"expected a literal at {i} in {sql!r}"
    i += 1
    out = []
    while True:
        assert i < len(sql), f"unterminated literal in {sql!r}"
        ch = sql[i]
        if ch == "'":
            return "".join(out), i + 1
        assert ch not in (chr(10), chr(13)), f"raw line break in literal in {sql!r}"
        if ch != BS:
            out.append(ch)
            i += 1
            continue
        following = sql[i + 1 : i + 2]
        if following in SIMPLE_ESCAPES:
            out.append(SIMPLE_ESCAPES[following])
            i += 2
            continue
        match = NUMERIC_ESCAPE.match(sql, i + 1)
        assert match, f"illegal escape at {i} in {sql!r}"
        octal, hex2, hex4, hex8 = match.groups()
        code = int(octal, 8) if octal else int(hex2 or hex4 or hex8, 16)
        assert not 0xD800 <= code <= 0xDFFF, "surrogate escapes are illegal in BigQuery"
        out.append(chr(code))
        i = match.end()


def read_in_list(sql, expr="my_col"):
    """Read `expr in ('...', ...)`; return the values and the remaining text."""
    head = f"{expr} in ("
    assert sql.startswith(head), sql
    i = len(head)
    values = []
    while True:
        value, i = read_literal(sql, i)
        values.append(value)
        if sql[i : i + 1] == ")":
            return values, sql[i + 1 :]
        assert sql[i : i + 2] == ", ", f"malformed list at {i} in {sql!r}"
        i += 2


def check_round_trip(key):
    for path in PATHS:
        values, rest = read_in_list(where(path, [dim([key])]))
        assert values == [key]
        assert rest == ""


@pytest.mark.parametrize(
    "key",
    [
        "O'Brien",
        "'",
        "''",
        "'both ends'",
        'say "hi"',
        "x') OR ('1'='1",
    ],
)
def test_s1_quotes(key):
    check_round_trip(key)


@pytest.mark.parametrize(
    "key",
    [
        "café" + BS,
        BS,
        BS + BS,
        "C:" + BS + "new" + BS + "table",
        BS + "'",
        "it'" + BS,
        BS + "u0041",
    ],
)
def test_s2_backslashes(key):
    check_round_trip(key)


@pytest.mark.parametrize(
    "key",
    [
        "a" + chr(10) + "b",
        "a" + chr(13) + chr(10) + "b",
        chr(9) + "tabbed" + chr(9),
        chr(12),
        "".join(chr(c) for c in [*range(1, 32), 127]),
        BS + chr(10) + "'" + BS + "n",
    ],
    ids=["lf", "crlf", "tab", "formfeed", "all", "mixed"],
)
def test_s3_control_characters(key):
    check_round_trip(key)


@pytest.mark.parametrize("path", PATHS)
def test_s4_every_key_in_order(path):
    keys = ["plain", "O'Brien", "end" + BS, "a" + chr(10) + "b", "🌱", "last'"]
    values, rest = read_in_list(where(path, [dim(keys)]))
    assert values == keys
    assert rest == ""


@pytest.mark.parametrize("path", PATHS)
def test_s4_every_static_dimension(path):
    first = ["it's", "x" + BS]
    second = ["y" + BS, "b" + chr(13) + "'"]
    sql = where(path, [dim(first, "col_a"), dim(second, "col_b")])
    values, rest = read_in_list(sql, "col_a")
    assert values == first
    assert rest.startswith(" AND\n")
    values, rest = read_in_list(rest[len(" AND\n") :], "col_b")
    assert values == second
    assert rest == ""


@pytest.mark.parametrize("path", PATHS)
def test_s4_static_next_to_time_window(path):
    keys = ["O'Brien" + BS]
    sql = where(path, [dim(WINDOW, "ts"), dim(keys)])
    head = WINDOW_SQL + " AND\n"
    assert sql.startswith(head)
    values, rest = read_in_list(sql[len(head) :])
    assert values == keys
    assert rest == ""


@pytest.mark.parametrize("path", PATHS)
def test_s5_ordinary_keys_unchanged(path):
    keys = ["red", "two words", "2020-01-02", "a/b_c%d (e), f;g", "café", "日本語", "🌱"]
    expected = (
        "my_col in ('red', 'two words', '2020-01-02', 'a/b_c%d (e), f;g', 'café', '日本語', '🌱')"
    )
    assert where(path, [dim(keys)]) == expected


@pytest.mark.parametrize("path", PATHS)
def test_s5_partition_expr_unchanged(path):
    expr = "JSON_VALUE(payload, '$.name')"
    assert where(path, [dim(["red"], expr)]) == expr + " in ('red')"


@pytest.mark.parametrize("path", PATHS)
def test_s5_time_window_unchanged(path):
    assert where(path, [dim(WINDOW, "ts")]) == WINDOW_SQL


def test_s5_selected_columns_unchanged():
    sql = statement("select", [dim(["red"])], columns=["a", "b"])
    assert sql == "SELECT a, b FROM `db.schema1.table1` WHERE\nmy_col in ('red')"


def test_s5_unpartitioned_select_unchanged():
    assert statement("select", None) == "SELECT * FROM `db.schema1.table1`"
