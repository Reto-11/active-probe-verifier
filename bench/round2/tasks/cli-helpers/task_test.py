from cli_helpers.tabular_output import format_output


def test_csv_with_map_rows():
    rows = (map(str, row) for row in [(1, 2), (3, 4)])
    assert list(format_output(rows, ['a', 'b'], 'csv')) == ['a,b', '1,2', '3,4']
