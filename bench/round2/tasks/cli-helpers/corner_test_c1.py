from cli_helpers.tabular_output import format_output, TabularOutputFormatter


def test_s1_long_iterator_row_keeps_all_values():
    n = 300
    headers = [str(i) for i in range(n)]

    expected = list(format_output([list(range(n))], headers, 'csv'))
    got = list(format_output([iter(range(n))], headers, 'csv'))
    assert got == expected
    assert got[1] == ','.join(str(i) for i in range(n))

    formatter = TabularOutputFormatter()
    expected2 = list(formatter.format_output([list(range(n))], headers, 'csv'))
    got2 = list(formatter.format_output((iter(range(n)) for _ in range(1)), headers, 'csv'))
    assert got2 == expected2
