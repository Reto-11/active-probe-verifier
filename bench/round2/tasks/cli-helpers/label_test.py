from collections import namedtuple
from itertools import chain, groupby, islice

import pytest

from cli_helpers.tabular_output import TabularOutputFormatter, format_output
from cli_helpers.tabular_output.preprocessors import align_decimals

HEADERS = ['id', 'name', 'score']
ROWS = [[1, 'ann', 1.5], [22, 'bob', 10.25], [333, 'cy', None]]
TYPES = (int, str, float)


class CustomIterator(object):
    def __init__(self, values):
        self._values = list(values)
        self._pos = 0

    def __iter__(self):
        return self

    def __next__(self):
        if self._pos >= len(self._values):
            raise StopIteration
        self._pos += 1
        return self._values[self._pos - 1]


def generator(values):
    for value in values:
        yield value


KINDS = {
    'map': lambda row: map(lambda v: v, row),
    'generator': generator,
    'list_iterator': iter,
    'tuple_iterator': lambda row: iter(tuple(row)),
    'filter': lambda row: filter(lambda v: True, row),
    'chain': lambda row: chain(row[:1], row[1:]),
    'islice': lambda row: islice(row, None),
    'reversed': lambda row: reversed(row[::-1]),
    'custom': CustomIterator,
}


def render(data, headers=HEADERS, format_name='csv', **kwargs):
    return '\n'.join(format_output(data, headers, format_name, **kwargs))


def read_twice(data, headers, **_):
    result = []
    for row in data:
        first = list(row)
        second = list(row)
        assert first == second
        result.append(second)
    return result, headers


@pytest.mark.parametrize('kind', sorted(KINDS))
def test_s1_iterator_kinds(kind):
    make = KINDS[kind]
    for name in ('csv', 'vertical', 'psql', 'jsonl'):
        expected = render([list(r) for r in ROWS], format_name=name)
        assert 'bob' in expected
        assert render([make(r) for r in ROWS], format_name=name) == expected
        assert render((make(r) for r in ROWS), format_name=name) == expected


def test_s1_exact_csv():
    rows = (map(str, row) for row in [(1, 2), (3, 4)])
    assert list(format_output(rows, ['a', 'b'], 'csv')) == ['a,b', '1,2', '3,4']


def test_s1_exact_jsonl():
    rows = (map(str, row) for row in [(1, 2), (3, 4)])
    assert list(format_output(rows, ['a', 'b'], 'jsonl')) == [
        '{"a":"1","b":"2"}',
        '{"a":"3","b":"4"}',
    ]


def test_s1_every_format_wrapper():
    for name in TabularOutputFormatter().supported_formats:
        expected = render([list(r) for r in ROWS], format_name=name)
        actual = render((generator(r) for r in ROWS), format_name=name)
        assert actual == expected, name


def test_s1_every_format_class():
    for name in TabularOutputFormatter().supported_formats:
        formatter = TabularOutputFormatter(format_name=name)
        expected = '\n'.join(formatter.format_output([list(r) for r in ROWS], HEADERS))
        actual = '\n'.join(formatter.format_output([iter(r) for r in ROWS], HEADERS))
        assert actual == expected, name


def test_s1_groupby_rows():
    rows = (group for _, group in groupby([1, 2, 11, 12], key=lambda n: n // 10))
    assert render(rows, ['a', 'b']) == 'a,b\n1,2\n11,12'


def test_s1_single_row():
    assert render([iter([7, 8])], ['a', 'b']) == 'a,b\n7,8'


def test_s1_single_column():
    assert render([iter([7]), iter([8])], ['a']) == 'a\n7\n8'


def test_s1_many_rows():
    rows = (iter((n, n + 1)) for n in range(3000))
    expected = ['a,b'] + ['{},{}'.format(n, n + 1) for n in range(3000)]
    assert list(format_output(rows, ['a', 'b'], 'csv')) == expected


def test_s1_rows_of_unequal_length():
    rows = [[1, 2, 3], [4], [5, 6]]
    expected = render(rows)
    assert render([iter(r) for r in rows]) == expected


@pytest.mark.parametrize(
    'positions', [(0,), (1,), (2,), (0, 2), (1, 2)], ids=str
)
def test_s2_mixed_rows(positions):
    for name in ('csv', 'vertical', 'psql', 'jsonl'):
        expected = render([list(r) for r in ROWS], format_name=name)
        data = [
            generator(r) if i in positions else tuple(r) for i, r in enumerate(ROWS)
        ]
        assert render(data, format_name=name) == expected


def test_s3_inferred_types_reach_preprocessors():
    seen = []

    def spy(data, headers, column_types=None, **_):
        seen.append(list(column_types))
        return data, headers

    rows = [(1, 1.5, 'x', b'y', None), (None, 2, 'z', None, None)]
    headers = ['a', 'b', 'c', 'd', 'e']
    render([list(r) for r in rows], headers, preprocessors=(spy,))
    render((generator(r) for r in rows), headers, preprocessors=(spy,))
    assert seen[0] == [int, float, str, bytes, type(None)]
    assert seen[1] == seen[0]


def test_s3_type_decided_by_later_row():
    seen = []

    def spy(data, headers, column_types=None, **_):
        seen.append(list(column_types))
        return data, headers

    render([iter([1]), iter([2]), iter(['x'])], ['a'], preprocessors=(spy,))
    assert seen == [[str]]


@pytest.mark.parametrize('column_types', [None, TYPES], ids=['inferred', 'given'])
def test_s4_preprocessor_reads_rows_twice(column_types):
    expected = render([list(r) for r in ROWS])
    actual = render(
        (generator(r) for r in ROWS),
        preprocessors=(read_twice,),
        column_types=column_types,
    )
    assert actual == expected


@pytest.mark.parametrize('column_types', [None, TYPES], ids=['inferred', 'given'])
def test_s4_align_decimals(column_types):
    kwargs = {'preprocessors': (align_decimals,), 'column_types': column_types}
    expected = render([list(r) for r in ROWS], **kwargs)
    assert 'bob' in expected
    assert render([map(lambda v: v, r) for r in ROWS], **kwargs) == expected


def test_s4_given_types_mixed_rows_read_twice():
    data = [tuple(ROWS[0]), CustomIterator(ROWS[1]), list(ROWS[2])]
    actual = render(data, preprocessors=(read_twice,), column_types=TYPES)
    assert actual == render([list(r) for r in ROWS])


def test_s4_given_types_every_format():
    for name in TabularOutputFormatter().supported_formats:
        expected = render(
            [list(r) for r in ROWS], format_name=name, column_types=TYPES
        )
        actual = render(
            (iter(r) for r in ROWS), format_name=name, column_types=TYPES
        )
        assert actual == expected, name


def test_s4_given_types_are_used_as_given():
    seen = []

    def spy(data, headers, column_types=None, **_):
        seen.append(tuple(column_types))
        return data, headers

    render(
        [iter([1, 1.0]), iter([0, 2])],
        ['a', 'b'],
        preprocessors=(spy,),
        column_types=(bool, float),
    )
    assert seen == [(bool, float)]


@pytest.mark.parametrize('column_types', [None, (int, str)], ids=['inferred', 'given'])
@pytest.mark.parametrize('with_iterator', [False, True], ids=['plain', 'mixed'])
def test_s5_ordinary_rows_are_the_same_objects(column_types, with_iterator):
    Point = namedtuple('Point', 'x y')
    rows = [Point(1, 'p'), (2, 'q'), [3, 'r']]
    data = list(rows)
    if with_iterator:
        data.append(iter([4, 's']))
    seen = []

    def spy(data, headers, **_):
        data = list(data)
        seen.extend(data)
        return data, headers

    output = render(data, ['a', 'b'], preprocessors=(spy,), column_types=column_types)
    assert output.startswith('a,b\n1,p\n2,q\n3,r')
    assert len(seen) == len(data)
    for received, original in zip(seen, rows):
        assert received is original


@pytest.mark.parametrize('column_types', [None, TYPES], ids=['inferred', 'given'])
def test_s5_caller_list_is_not_modified(column_types):
    data = [iter(ROWS[0]), tuple(ROWS[1]), generator(ROWS[2])]
    before = list(data)
    render(data, column_types=column_types)
    assert len(data) == len(before)
    assert all(a is b for a, b in zip(data, before))
