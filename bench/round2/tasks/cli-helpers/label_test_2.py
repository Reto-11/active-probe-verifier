# -*- coding: utf-8 -*-
import itertools
import operator
from collections import namedtuple

from cli_helpers.tabular_output import format_output, TabularOutputFormatter

FORMATS = sorted(TabularOutputFormatter().supported_formats)
HEADERS = ['a', 'b', 'c']
ROWS = [(1, 'x', 2.5), (20, 'yy', 3.25), (300, 'zzz', 4.0)]
TYPES_ABC = [int, str, float]
TYPED_HEADERS = ['p', 'q', 'r', 's', 't']
TYPED_ROWS = [
    (1, 2.5, None, 'x', 7),
    (None, 3, 'y', 4, 8.5),
    (5, None, 6, None, None),
]

Point = namedtuple('Point', ['a', 'b', 'c'])


class CustomIterator(object):
    def __init__(self, values):
        self._values = list(values)
        self._pos = 0

    def __iter__(self):
        return self

    def __next__(self):
        if self._pos >= len(self._values):
            raise StopIteration
        value = self._values[self._pos]
        self._pos += 1
        return value

    next = __next__


class FragileRow(object):
    # Yields nothing any more once data has been asked for the next row,
    # like the groups of itertools.groupby.
    def __init__(self, values):
        self._it = iter(list(values))
        self.alive = True

    def __iter__(self):
        return self

    def __next__(self):
        if not self.alive:
            raise StopIteration
        return next(self._it)

    next = __next__


def fragile_data(rows, mask=None):
    if mask is None:
        mask = [True] * len(rows)
    prev = None
    for values, fragile in zip(rows, mask):
        if prev is not None:
            prev.alive = False
            prev = None
        if fragile:
            prev = FragileRow(values)
            yield prev
        else:
            yield values
    if prev is not None:
        prev.alive = False


def groupby_data(rows, as_generator=False):
    flat = [(i, v) for i, row in enumerate(rows) for v in row]
    for _, group in itertools.groupby(flat, key=operator.itemgetter(0)):
        if as_generator:
            yield (v for _, v in group)
        else:
            yield map(operator.itemgetter(1), group)


ROW_KINDS = [
    ('map', lambda v: map(lambda x: x, v)),
    ('generator', lambda v: (x for x in v)),
    ('list_iterator', lambda v: iter(list(v))),
    ('tuple_iterator', lambda v: iter(tuple(v))),
    ('filter', lambda v: filter(lambda x: True, v)),
    ('islice', lambda v: itertools.islice(list(v), None)),
    ('chain', lambda v: itertools.chain(list(v)[:1], list(v)[1:])),
    ('reversed', lambda v: reversed(list(reversed(list(v))))),
    ('dict_values', lambda v: iter(dict(enumerate(v)).values())),
    ('custom', lambda v: CustomIterator(v)),
]


def run(data, fmt, headers=None, **kwargs):
    if headers is None:
        headers = HEADERS
    return list(format_output(data, list(headers), fmt, **kwargs))


def as_lists(rows):
    return [list(r) for r in rows]


def make_capture():
    store = {}

    def capture(data, headers, **kwargs):
        rows = list(data)
        store['rows'] = rows
        store['column_types'] = kwargs.get('column_types')
        store['first'] = [list(r) for r in rows]
        store['second'] = [list(r) for r in rows]
        return rows, headers

    return capture, store


def inferred_types(data, headers):
    capture, store = make_capture()
    run(data, 'csv', headers=headers, preprocessors=(capture,))
    return list(store['column_types'])


# ---------------------------------------------------------------- S1

def test_s1_csv_exact_output_for_iterator_rows():
    data = (map(lambda v: v, row) for row in [(1, 'x'), (2, 'y')])
    assert run(data, 'csv', headers=['a', 'b']) == ['a,b', '1,x', '2,y']
    data = ((v for v in row) for row in [('p', 'q'), ('r', 's'), ('t', 'u')])
    assert run(data, 'csv', headers=['a', 'b']) == ['a,b', 'p,q', 'r,s', 't,u']


def test_s1_every_iterator_kind_in_every_format():
    for fmt in FORMATS:
        expected = run(as_lists(ROWS), fmt)
        for name, make in ROW_KINDS:
            data = (make(r) for r in ROWS)
            assert run(data, fmt) == expected, (fmt, name)


def test_s1_formatter_method_in_every_format():
    for fmt in FORMATS:
        expected = run(as_lists(ROWS), fmt)
        default = TabularOutputFormatter(format_name=fmt)
        out = default.format_output((map(lambda x: x, r) for r in ROWS), HEADERS)
        assert list(out) == expected, fmt
        explicit = TabularOutputFormatter()
        out = explicit.format_output((CustomIterator(r) for r in ROWS), HEADERS, fmt)
        assert list(out) == expected, fmt


def test_s1_groupby_rows_in_every_format():
    for fmt in FORMATS:
        expected = run(as_lists(ROWS), fmt)
        assert run(groupby_data(ROWS), fmt) == expected, fmt
        assert run(groupby_data(ROWS, as_generator=True), fmt) == expected, fmt


def test_s1_rows_read_before_next_row_requested_both_entry_points():
    for fmt in FORMATS:
        expected = run(as_lists(ROWS), fmt)
        assert run(fragile_data(ROWS), fmt) == expected, fmt
        formatter = TabularOutputFormatter(format_name=fmt)
        out = formatter.format_output(fragile_data(ROWS), HEADERS)
        assert list(out) == expected, fmt


def test_s1_various_data_containers_holding_iterator_rows():
    containers = [
        ('list', lambda rows: [iter(r) for r in rows]),
        ('tuple', lambda rows: tuple(map(lambda x: x, r) for r in rows)),
        ('generator', lambda rows: ((x for x in r) for r in rows)),
        ('iterator', lambda rows: iter([iter(r) for r in rows])),
        ('map', lambda rows: map(iter, rows)),
    ]
    for fmt in FORMATS:
        expected = run(as_lists(ROWS), fmt)
        for name, make in containers:
            assert run(make(ROWS), fmt) == expected, (fmt, name)


def test_s1_many_rows_and_wide_rows():
    many = [tuple(i * 7 + j for j in range(6)) for i in range(250)]
    many_headers = ['h%d' % j for j in range(6)]
    wide = [tuple('v%d_%d' % (i, j) for j in range(40)) for i in range(2)]
    wide_headers = ['w%d' % j for j in range(40)]
    for fmt in FORMATS:
        expected = run(as_lists(many), fmt, headers=many_headers)
        data = (map(lambda x: x, r) for r in many)
        assert run(data, fmt, headers=many_headers) == expected, fmt
        expected = run(as_lists(wide), fmt, headers=wide_headers)
        assert run(fragile_data(wide), fmt, headers=wide_headers) == expected, fmt


def test_s1_single_column_and_single_row():
    rows = [(5,), (60,)]
    one = [('a', 1, 2.0)]
    for fmt in FORMATS:
        expected = run(as_lists(rows), fmt, headers=['only'])
        assert run((iter(r) for r in rows), fmt, headers=['only']) == expected, fmt
        expected = run(as_lists(one), fmt)
        assert run(fragile_data(one), fmt) == expected, fmt


def test_s1_missing_values_in_iterator_rows():
    rows = [(None, 'x', 1), (2, None, None), (3, 'z', None)]
    for fmt in FORMATS:
        expected = run(as_lists(rows), fmt)
        data = (map(lambda x: x, r) for r in rows)
        assert run(data, fmt) == expected, fmt


def test_s1_repeated_calls_on_one_formatter_leave_no_state():
    formats_before = sorted(TabularOutputFormatter().supported_formats)
    formatter = TabularOutputFormatter()
    for fmt in FORMATS:
        expected = run(as_lists(ROWS), fmt)
        for _ in range(2):
            out = formatter.format_output(
                (map(lambda x: x, r) for r in ROWS), HEADERS, fmt)
            assert list(out) == expected, fmt
        assert list(formatter.format_output(as_lists(ROWS), HEADERS, fmt)) == expected, fmt
        assert list(formatter.format_output(list(ROWS), HEADERS, fmt)) == expected, fmt
    assert sorted(TabularOutputFormatter().supported_formats) == formats_before
    assert formatter.format_name is None


# ---------------------------------------------------------------- S2

def test_s2_iterator_and_tuple_rows_mixed_in_every_order():
    for fmt in FORMATS:
        expected = run(as_lists(ROWS), fmt)
        for mask in itertools.product([False, True], repeat=len(ROWS)):
            data = [map(lambda x: x, r) if m else r for r, m in zip(ROWS, mask)]
            assert run(data, fmt) == expected, (fmt, mask)


def test_s2_fragile_and_named_tuple_rows_mixed_with_and_without_column_types():
    rows = [Point(*r) for r in ROWS] + [Point(4, 'w', 1.5)]
    plain = as_lists(rows)
    for fmt in FORMATS:
        for kwargs in ({}, {'column_types': list(TYPES_ABC)}):
            expected = run(plain, fmt, **kwargs)
            for mask in itertools.product([False, True], repeat=len(rows)):
                got = run(fragile_data(rows, mask), fmt, **kwargs)
                assert got == expected, (fmt, mask, kwargs)


def test_s2_mixed_rows_preprocessor_sees_values_and_original_objects():
    values = [(1, 'x', 2.5), (20, 'yy', 3.25), (300, 'zzz', 4.0), (5, 'v', 1.25), (7, 'q', 0.5)]
    for kwargs in ({}, {'column_types': list(TYPES_ABC)}):
        for fmt in FORMATS:
            p0 = Point(*values[0])
            t2 = values[2]
            l4 = list(values[4])
            items = [p0, map(lambda x: x, values[1]), t2, CustomIterator(values[3]), l4]
            capture, store = make_capture()
            formatter = TabularOutputFormatter(format_name=fmt)
            out = list(formatter.format_output(
                (r for r in items), HEADERS, preprocessors=(capture,), **kwargs))
            assert out == run(as_lists(values), fmt, **kwargs), fmt
            assert len(store['rows']) == 5
            assert store['rows'][0] is p0
            assert store['rows'][2] is t2
            assert store['rows'][4] is l4
            assert store['first'] == as_lists(values)
            assert store['second'] == as_lists(values)


# ---------------------------------------------------------------- S3

def test_s3_inferred_types_match_list_rows():
    expected = inferred_types(as_lists(TYPED_ROWS), TYPED_HEADERS)
    assert expected == [int, float, str, str, float]
    for name, make in ROW_KINDS:
        got = inferred_types((make(r) for r in TYPED_ROWS), TYPED_HEADERS)
        assert got == expected, name
    assert inferred_types(fragile_data(TYPED_ROWS), TYPED_HEADERS) == expected
    assert inferred_types(groupby_data(TYPED_ROWS), TYPED_HEADERS) == expected


def test_s3_inferred_types_for_mixed_rows_every_order():
    expected = inferred_types(as_lists(TYPED_ROWS), TYPED_HEADERS)
    for mask in itertools.product([False, True], repeat=len(TYPED_ROWS)):
        data = [iter(r) if m else r for r, m in zip(TYPED_ROWS, mask)]
        assert inferred_types(data, TYPED_HEADERS) == expected, mask
        assert inferred_types(fragile_data(TYPED_ROWS, mask), TYPED_HEADERS) == expected, mask


def test_s3_inferred_types_through_formatter_method():
    datasets = [
        (TYPED_HEADERS, TYPED_ROWS),
        (['x', 'y', 'z'], [(b'ab', True, 1), (b'cd', False, None), (None, True, 2.5)]),
    ]
    for headers, rows in datasets:
        ref_capture, ref_store = make_capture()
        formatter = TabularOutputFormatter(format_name='csv')
        list(formatter.format_output(as_lists(rows), headers, preprocessors=(ref_capture,)))
        expected = list(ref_store['column_types'])
        for source in (lambda: fragile_data(rows),
                       lambda: (map(lambda x: x, r) for r in rows),
                       lambda: groupby_data(rows, as_generator=True)):
            capture, store = make_capture()
            list(formatter.format_output(source(), headers, preprocessors=(capture,)))
            assert list(store['column_types']) == expected


# ---------------------------------------------------------------- S4

def _sources():
    return [
        ('map', lambda: (map(lambda x: x, r) for r in ROWS)),
        ('fragile', lambda: fragile_data(ROWS)),
        ('groupby', lambda: groupby_data(ROWS)),
        ('list_of_iterators', lambda: [CustomIterator(r) for r in ROWS]),
    ]


def test_s4_preprocessor_reads_rows_twice_without_column_types():
    for fmt in FORMATS:
        expected = run(as_lists(ROWS), fmt)
        for name, source in _sources():
            capture, store = make_capture()
            out = run(source(), fmt, preprocessors=(capture,))
            assert store['first'] == as_lists(ROWS), (fmt, name)
            assert store['second'] == as_lists(ROWS), (fmt, name)
            assert out == expected, (fmt, name)


def test_s4_preprocessor_reads_rows_twice_with_column_types():
    for fmt in FORMATS:
        expected = run(as_lists(ROWS), fmt, column_types=list(TYPES_ABC))
        for name, source in _sources():
            capture, store = make_capture()
            out = run(source(), fmt, preprocessors=(capture,), column_types=list(TYPES_ABC))
            assert store['first'] == as_lists(ROWS), (fmt, name)
            assert store['second'] == as_lists(ROWS), (fmt, name)
            assert out == expected, (fmt, name)


def test_s4_two_user_preprocessors_each_read_rows_repeatedly():
    for kwargs in ({}, {'column_types': list(TYPES_ABC)}):
        for fmt in FORMATS:
            c1, s1 = make_capture()
            c2, s2 = make_capture()
            formatter = TabularOutputFormatter(format_name=fmt)
            out = list(formatter.format_output(
                fragile_data(ROWS), HEADERS, preprocessors=(c1, c2), **kwargs))
            assert out == run(as_lists(ROWS), fmt, **kwargs), (fmt, kwargs)
            for store in (s1, s2):
                assert store['first'] == as_lists(ROWS)
                assert store['second'] == as_lists(ROWS)


def test_s4_passed_column_types_used_as_given():
    for given in ([str, str, str], [int, str, float]):
        for fmt in FORMATS:
            expected = run(as_lists(ROWS), fmt, column_types=list(given))
            capture, store = make_capture()
            out = run(fragile_data(ROWS), fmt, preprocessors=(capture,), column_types=list(given))
            assert out == expected, (fmt, given)
            assert list(store['column_types']) == given
            capture, store = make_capture()
            formatter = TabularOutputFormatter(format_name=fmt)
            out = list(formatter.format_output(
                (map(lambda x: x, r) for r in ROWS), HEADERS,
                preprocessors=(capture,), column_types=list(given)))
            assert out == expected, (fmt, given)
            assert list(store['column_types']) == given


def test_s4_every_iterator_kind_with_column_types_both_entry_points():
    for fmt in FORMATS:
        expected = run(as_lists(ROWS), fmt, column_types=list(TYPES_ABC))
        formatter = TabularOutputFormatter(format_name=fmt)
        for name, make in ROW_KINDS:
            got = run((make(r) for r in ROWS), fmt, column_types=list(TYPES_ABC))
            assert got == expected, (fmt, name)
            got = list(formatter.format_output(
                (make(r) for r in ROWS), HEADERS, column_types=list(TYPES_ABC)))
            assert got == expected, (fmt, name)
        got = list(formatter.format_output(
            groupby_data(ROWS), HEADERS, column_types=list(TYPES_ABC)))
        assert got == expected, fmt


# ---------------------------------------------------------------- S5

def test_s5_ordinary_rows_reach_preprocessor_as_same_objects():
    containers = [list, tuple, lambda rows: (r for r in rows), lambda rows: iter(list(rows))]
    for kwargs in ({}, {'column_types': list(TYPES_ABC)}):
        for container in containers:
            originals = [Point(1, 'x', 2.5), (20, 'yy', 3.25), [300, 'zzz', 4.0]]
            capture, store = make_capture()
            out = run(container(originals), 'csv', preprocessors=(capture,), **kwargs)
            assert out == run(as_lists(ROWS), 'csv', **kwargs)
            assert len(store['rows']) == 3
            for got, orig in zip(store['rows'], originals):
                assert got is orig


def test_s5_identity_in_every_format_through_formatter_method():
    for kwargs in ({}, {'column_types': list(TYPES_ABC)}):
        for fmt in FORMATS:
            originals = [Point(*r) for r in ROWS]
            capture, store = make_capture()
            formatter = TabularOutputFormatter(format_name=fmt)
            list(formatter.format_output(
                list(originals), HEADERS, preprocessors=(capture,), **kwargs))
            assert len(store['rows']) == len(originals)
            for got, orig in zip(store['rows'], originals):
                assert got is orig, (fmt, kwargs)


def test_s5_list_data_not_modified():
    for kwargs in ({}, {'column_types': list(TYPES_ABC)}):
        for fmt in FORMATS:
            p = Point(1, 'x', 2.5)
            inner = [300, 'zzz', 4.0]
            it = map(lambda x: x, (20, 'yy', 3.25))
            ci = CustomIterator((5, 'v', 1.25))
            data = [p, it, inner, ci]
            snapshot = list(data)
            capture, store = make_capture()
            run(data, fmt, preprocessors=(capture,), **kwargs)
            assert len(data) == len(snapshot), (fmt, kwargs)
            assert all(a is b for a, b in zip(data, snapshot)), (fmt, kwargs)
            plain = [list(r) for r in ROWS]
            plain_snapshot = list(plain)
            formatter = TabularOutputFormatter(format_name=fmt)
            list(formatter.format_output(plain, HEADERS, **kwargs))
            assert len(plain) == len(plain_snapshot)
            assert all(a is b for a, b in zip(plain, plain_snapshot)), (fmt, kwargs)
