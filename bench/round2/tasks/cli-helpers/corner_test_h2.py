from collections import namedtuple

from cli_helpers.tabular_output import format_output


def test_s5_namedtuple_with_next_field_is_same_object():
    Link = namedtuple('Link', ['id', 'next'])
    rows = [Link(1, 2), Link(2, 3)]
    seen = []

    def spy(data, headers, **_):
        data = list(data)
        seen.extend(data)
        return data, headers

    list(format_output(list(rows), ['id', 'next'], 'csv', preprocessors=(spy,)))
    assert len(seen) == 2
    for got, orig in zip(seen, rows):
        assert got is orig
