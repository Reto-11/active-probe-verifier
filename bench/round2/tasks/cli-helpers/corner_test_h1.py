from cli_helpers.tabular_output import format_output


class Record(object):
    def __init__(self, *values):
        self._values = values

    def __iter__(self):
        return iter(self._values)


def test_s5_reiterable_row_without_len_is_same_object():
    rows = [Record(1, 'x'), Record(2, 'y')]
    for column_types in (None, [int, str]):
        seen = []

        def spy(data, headers, **_):
            data = list(data)
            seen.extend(data)
            return data, headers

        list(format_output(list(rows), ['a', 'b'], 'csv', preprocessors=(spy,), column_types=column_types))
        assert len(seen) == 2
        for got, orig in zip(seen, rows):
            assert got is orig
