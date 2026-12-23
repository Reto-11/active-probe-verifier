import sqlite3

from cli_helpers.tabular_output import format_output


def test_s5_sqlite_rows_reach_preprocessor_as_same_objects():
    conn = sqlite3.connect(':memory:')
    conn.row_factory = sqlite3.Row
    rows = conn.execute("select 1 as a, 'x' as b union all select 2, 'y'").fetchall()
    assert len(rows) == 2
    seen = []

    def spy(data, headers, **_):
        data = list(data)
        seen.extend(data)
        return data, headers

    list(format_output(rows, ['a', 'b'], 'csv', preprocessors=(spy,)))
    assert len(seen) == 2
    for got, orig in zip(seen, rows):
        assert got is orig
