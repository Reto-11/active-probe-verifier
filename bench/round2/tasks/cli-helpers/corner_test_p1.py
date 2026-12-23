import pytest

from cli_helpers.tabular_output import format_output


class Record(tuple):
    """A tuple row with lenient attribute access: unknown columns are None."""

    def __getattr__(self, name):
        return None


def test_s5_non_iterator_row_with_lenient_getattr_keeps_identity():
    rows = [Record(('1', '2')), Record(('3', '4'))]

    # These rows are ordinary re-iterable tuples, not iterators.
    with pytest.raises(TypeError):
        next(rows[0])
    assert iter(rows[0]) is not rows[0]

    seen = []

    def grab(data, headers, **_):
        data = list(data)
        seen.extend(data)
        return data, headers

    list(format_output(rows, ['a', 'b'], 'csv', preprocessors=(grab,)))

    assert len(seen) == len(rows)
    assert all(got is original for got, original in zip(seen, rows))
