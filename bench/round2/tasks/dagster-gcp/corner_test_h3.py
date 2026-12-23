import re

from dagster._core.storage.db_io_manager import TablePartitionDimension, TableSlice
from dagster_gcp.bigquery.io_manager import BigQueryClient

BS = chr(92)
SIMPLE = {
    "a": chr(7),
    "b": chr(8),
    "f": chr(12),
    "n": chr(10),
    "r": chr(13),
    "t": chr(9),
    "v": chr(11),
    BS: BS,
    "?": "?",
    '"': '"',
    "'": "'",
    "`": "`",
}
NUMERIC = re.compile(
    "([0-3][0-7]{2})|[xX]([0-9a-fA-F]{2})|u([0-9a-fA-F]{4})|U([0-9a-fA-F]{8})"
)


def read_literal(sql, i):
    assert sql[i : i + 1] == "'"
    i += 1
    out = []
    while True:
        assert i < len(sql), "unterminated literal"
        ch = sql[i]
        if ch == "'":
            return "".join(out), i + 1
        assert ch not in (chr(10), chr(13)), "raw line break in literal"
        if ch != BS:
            out.append(ch)
            i += 1
            continue
        nxt = sql[i + 1 : i + 2]
        if nxt and nxt in SIMPLE:
            out.append(SIMPLE[nxt])
            i += 2
            continue
        m = NUMERIC.match(sql, i + 1)
        assert m, "illegal escape"
        octal, hex2, hex4, hex8 = m.groups()
        code = int(octal, 8) if octal else int(hex2 or hex4 or hex8, 16)
        out.append(chr(code))
        i = m.end()


def test_s2_deep_windows_path_round_trips():
    key = "C:" + BS + BS.join(f"dir{i}" for i in range(40)) + BS + "file.csv"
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
    value, end = read_literal(sql, len(prefix))
    assert value == key
    assert sql[end:] == ")"
