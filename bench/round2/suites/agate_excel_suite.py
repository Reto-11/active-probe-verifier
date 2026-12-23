import datetime
import io
import re
import struct
from decimal import Decimal

import agate
import agateexcel  # noqa: F401
import pytest

# ---------------------------------------------------------------------------
# Minimal BIFF8 workbook builder
# ---------------------------------------------------------------------------

FORMATS = (0, 14, 22, 15, 21)  # General, m/d/yy, m/d/yy h:mm, d-mmm-yy, h:mm:ss
GENERAL, F_DATE, F_DATETIME, F_DMY, F_TIME = range(5)

DATEMODES = pytest.mark.parametrize('datemode', [0, 1], ids=['1900', '1904'])


class D:
    """A date cell with a chosen cell format."""

    def __init__(self, value, xf=F_DATE):
        self.value = value
        self.xf = xf


class Err:
    def __init__(self, code=7):
        self.code = code


def rec(opcode, data=b''):
    return struct.pack('<HH', opcode, len(data)) + data


def serial(value, datemode):
    epoch = datetime.date(1904, 1, 1) if datemode else datetime.date(1899, 12, 30)
    if isinstance(value, datetime.datetime):
        delta = value - datetime.datetime.combine(epoch, datetime.time())
        return delta.days + delta.seconds / 86400.0
    return float((value - epoch).days)


def cell(r, c, v, datemode):
    if v is None:
        return b''
    if isinstance(v, datetime.date):
        v = D(v)
    if isinstance(v, str):
        return rec(0x0204, struct.pack('<HHHHB', r, c, 0, len(v), 1) + v.encode('utf-16-le'))
    if isinstance(v, bool):
        return rec(0x0205, struct.pack('<HHHBB', r, c, 0, int(v), 0))
    if isinstance(v, Err):
        return rec(0x0205, struct.pack('<HHHBB', r, c, 0, v.code, 1))
    if isinstance(v, D):
        return rec(0x0203, struct.pack('<HHHd', r, c, v.xf, serial(v.value, datemode)))
    return rec(0x0203, struct.pack('<HHHd', r, c, 0, float(v)))


def make_book(sheets, datemode=0):
    def bof(kind):
        return rec(0x0809, struct.pack('<HHHHII', 0x0600, kind, 0x0DBB, 0x07CC, 0, 6))

    def book_globals(offsets):
        out = bof(0x0005) + rec(0x0042, struct.pack('<H', 1200))
        if datemode:
            out += rec(0x0022, struct.pack('<H', 1))
        for fmt in FORMATS:
            out += rec(0x00E0, struct.pack('<HHH', 0, fmt, 0) + bytes(14))
        for (name, _), off in zip(sheets, offsets):
            out += rec(0x0085, struct.pack('<iBBBB', off, 0, 0, len(name), 1) + name.encode('utf-16-le'))
        return out + rec(0x000A)

    bodies = []
    for _, rows in sheets:
        body = bof(0x0010)
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                body += cell(r, c, value, datemode)
        body += rec(0x000A)
        bodies.append(body)

    pos = len(book_globals([0] * len(sheets)))
    offsets = []
    for b in bodies:
        offsets.append(pos)
        pos += len(b)
    return book_globals(offsets) + b''.join(bodies)


def make_xls(rows, datemode=0, name='Sheet1'):
    return make_book([(name, rows)], datemode)


def load(data, **kw):
    return agate.Table.from_xls(io.BytesIO(data), **kw)


def col_table(values, datemode=0, header='when', **kw):
    return load(make_xls([[header]] + [[v] for v in values], datemode), **kw)


def is_date(v):
    return isinstance(v, (datetime.date, D))


def shown(v):
    if isinstance(v, D):
        v = v.value
    if isinstance(v, datetime.datetime) and v.time() != datetime.time(0):
        return v.strftime('%Y-%m-%d %H:%M:%S')
    return v.strftime('%Y-%m-%d')


def check_mixed(values, datemode=0):
    """Mixed column: dates shown as text, every other cell as it is without dates."""
    table = col_table(values, datemode)
    base = col_table(['x' if is_date(v) else v for v in values], datemode)
    assert isinstance(table.column_types[0], agate.Text)
    got = list(table.columns[0])
    base_vals = list(base.columns[0])
    assert len(got) == len(values)
    expected = [shown(v) if is_date(v) else base_vals[i] for i, v in enumerate(values)]
    assert got == expected
    return got


MIDNIGHTS = [
    datetime.date(1904, 1, 2),
    datetime.date(1970, 1, 1),
    datetime.date(1999, 12, 31),
    datetime.date(2024, 2, 29),
    datetime.date(2026, 1, 2),
    datetime.date(2079, 6, 6),
]

WITH_TIMES = [
    datetime.datetime(2026, 1, 2, 3, 4, 5),
    datetime.datetime(1999, 12, 31, 23, 59, 59),
    datetime.datetime(2024, 2, 29, 12, 0, 0),
    datetime.datetime(1970, 1, 1, 0, 0, 1),
    datetime.datetime(2079, 6, 6, 6, 30, 15),
]


# ---------------------------------------------------------------------------
# Reported case
# ---------------------------------------------------------------------------

@DATEMODES
def test_reported_example(datemode):
    data = make_xls([
        ['when'],
        ['unknown'],
        [datetime.date(2026, 1, 2)],
        [datetime.datetime(2026, 1, 2, 3, 4, 5)],
    ], datemode)
    table = load(data)
    assert table.column_names == ('when',)
    assert isinstance(table.column_types[0], agate.Text)
    assert list(table.columns['when']) == ['unknown', '2026-01-02', '2026-01-02 03:04:05']


@DATEMODES
def test_no_serial_numbers_leak(datemode):
    values = ['unknown'] + MIDNIGHTS + WITH_TIMES
    got = check_mixed(values, datemode)
    for v in got[1:]:
        assert re.match(r'^\d{4}-\d\d-\d\d( \d\d:\d\d:\d\d)?$', v)


# ---------------------------------------------------------------------------
# Position of the date within the column
# ---------------------------------------------------------------------------

@DATEMODES
def test_text_then_date(datemode):
    assert check_mixed(['note', datetime.date(2026, 1, 2)], datemode) == ['note', '2026-01-02']


@DATEMODES
def test_date_then_text(datemode):
    assert check_mixed([datetime.date(2026, 1, 2), 'note'], datemode) == ['2026-01-02', 'note']


@DATEMODES
def test_date_between_text(datemode):
    assert check_mixed(['a', datetime.date(2026, 1, 2), 'b'], datemode) == ['a', '2026-01-02', 'b']


@DATEMODES
def test_date_last_after_many_texts(datemode):
    values = ['t%d' % i for i in range(30)] + [datetime.datetime(2026, 1, 2, 3, 4, 5)]
    got = check_mixed(values, datemode)
    assert got[-1] == '2026-01-02 03:04:05'


@DATEMODES
def test_date_first_after_many_texts_following(datemode):
    values = [datetime.datetime(2026, 1, 2, 3, 4, 5)] + ['t%d' % i for i in range(30)]
    got = check_mixed(values, datemode)
    assert got[0] == '2026-01-02 03:04:05'


@DATEMODES
def test_interleaved_dates_and_text(datemode):
    values = []
    for i in range(10):
        values.append('n%d' % i)
        values.append(datetime.date(2020, 1, 1) + datetime.timedelta(days=i))
        values.append(datetime.datetime(2021, 5, 5, i, i, i))
    check_mixed(values, datemode)


# ---------------------------------------------------------------------------
# Date values and formats
# ---------------------------------------------------------------------------

@DATEMODES
@pytest.mark.parametrize('day', MIDNIGHTS)
def test_midnight_dates_in_mixed_column(day, datemode):
    got = check_mixed(['x', day, 'y'], datemode)
    assert got[1] == day.isoformat()


@DATEMODES
@pytest.mark.parametrize('moment', WITH_TIMES)
def test_datetimes_in_mixed_column(moment, datemode):
    got = check_mixed(['x', moment, 'y'], datemode)
    assert got[1] == moment.strftime('%Y-%m-%d %H:%M:%S')


@DATEMODES
@pytest.mark.parametrize('xf', [F_DATE, F_DATETIME, F_DMY, F_TIME])
def test_midnight_is_date_only_whatever_format(xf, datemode):
    got = check_mixed(['x', D(datetime.date(2026, 1, 2), xf), D(datetime.datetime(2026, 3, 4), xf)], datemode)
    assert got[1:] == ['2026-01-02', '2026-03-04']


@DATEMODES
@pytest.mark.parametrize('xf', [F_DATE, F_DATETIME, F_DMY, F_TIME])
def test_time_of_day_shown_whatever_format(xf, datemode):
    got = check_mixed(['x', D(datetime.datetime(2026, 1, 2, 3, 4, 5), xf)], datemode)
    assert got[1] == '2026-01-02 03:04:05'


@pytest.mark.parametrize('day', [datetime.date(1900, 3, 1), datetime.date(1950, 6, 15), datetime.date(1904, 1, 2)])
def test_early_dates_1900_system(day):
    got = check_mixed(['x', day, datetime.datetime(day.year, day.month, day.day, 8, 9, 10)], 0)
    assert got[1] == day.isoformat()
    assert got[2] == day.isoformat() + ' 08:09:10'


def test_1904_system_specific_values():
    data = make_xls([['when'], ['x'], [datetime.date(2026, 1, 2)], [datetime.datetime(2026, 1, 2, 3, 4, 5)]], 1)
    assert list(load(data).columns[0]) == ['x', '2026-01-02', '2026-01-02 03:04:05']


def test_same_dates_both_systems_agree():
    values = ['x'] + MIDNIGHTS + WITH_TIMES
    assert list(col_table(values, 0).columns[0]) == list(col_table(values, 1).columns[0])


# ---------------------------------------------------------------------------
# Other cell kinds in the mixed column keep their values
# ---------------------------------------------------------------------------

@DATEMODES
def test_plain_number_stays_number_text(datemode):
    got = check_mixed([42.5, datetime.date(2026, 1, 2), datetime.datetime(2026, 1, 2, 3, 4, 5)], datemode)
    assert got == ['42.5', '2026-01-02', '2026-01-02 03:04:05']


@DATEMODES
def test_numbers_only_with_dates(datemode):
    got = check_mixed([1, 2.5, datetime.date(2026, 1, 2), 7, -3.25], datemode)
    assert got[1] == '2.5' and got[2] == '2026-01-02' and got[4] == '-3.25'


@DATEMODES
def test_general_number_equal_to_a_serial_is_not_converted(datemode):
    got = check_mixed(['a', 46024, datetime.date(2026, 1, 2)], datemode)
    assert got == ['a', '46024.0', '2026-01-02']


@DATEMODES
def test_booleans_with_dates(datemode):
    check_mixed([True, datetime.date(2026, 1, 2), False, datetime.datetime(2026, 1, 2, 1, 2, 3)], datemode)


@DATEMODES
def test_errors_with_dates(datemode):
    check_mixed([Err(7), datetime.date(2026, 1, 2), Err(15), datetime.datetime(2026, 1, 2, 1, 2, 3)], datemode)


@DATEMODES
def test_empty_cells_stay_null(datemode):
    table = col_table([None, datetime.date(2026, 1, 2), None, 'x', None, datetime.datetime(2026, 1, 2, 3, 4, 5)],
                      datemode)
    assert isinstance(table.column_types[0], agate.Text)
    assert list(table.columns[0]) == [None, '2026-01-02', None, 'x', None, '2026-01-02 03:04:05']


@DATEMODES
def test_everything_mixed_together(datemode):
    values = ['note', datetime.date(2026, 1, 2), 42.5, None, True, Err(7),
              datetime.datetime(2026, 1, 2, 3, 4, 5), 'end']
    got = check_mixed(values, datemode)
    assert got[0] == 'note' and got[2] == '42.5' and got[3] is None and got[-1] == 'end'


@DATEMODES
def test_numeric_looking_text_unchanged(datemode):
    got = check_mixed(['123', datetime.date(2026, 1, 2), '2026-01-02 text'], datemode)
    assert got[0] == '123' and got[2] == '2026-01-02 text'


# ---------------------------------------------------------------------------
# Larger input
# ---------------------------------------------------------------------------

@DATEMODES
def test_large_mixed_column(datemode):
    values = []
    for i in range(2000):
        k = i % 8
        if k == 0:
            values.append('note%d' % i)
        elif k == 1:
            values.append(datetime.date(2000, 1, 1) + datetime.timedelta(days=i))
        elif k == 2:
            values.append(datetime.datetime(2001, 1, 1, i % 24, i % 60, (i * 7) % 60) + datetime.timedelta(days=i))
        elif k == 3:
            values.append(i + 0.5)
        elif k == 4:
            values.append(None)
        elif k == 5:
            values.append(bool(i % 2))
        elif k == 6:
            values.append(Err(7))
        else:
            values.append('end%d' % i)
    got = check_mixed(values, datemode)
    assert len(got) == 2000


# ---------------------------------------------------------------------------
# Unchanged behaviour of other columns
# ---------------------------------------------------------------------------

@DATEMODES
def test_date_only_column_unchanged(datemode):
    table = col_table(MIDNIGHTS, datemode)
    assert isinstance(table.column_types[0], agate.Date)
    assert not isinstance(table.column_types[0], agate.DateTime)
    assert list(table.columns[0]) == MIDNIGHTS


@DATEMODES
def test_date_only_column_with_empty_cells(datemode):
    d1, d2 = datetime.date(2026, 1, 2), datetime.date(2025, 12, 31)
    table = col_table([None, d1, None, d2], datemode)
    assert isinstance(table.column_types[0], agate.Date)
    assert list(table.columns[0]) == [None, d1, None, d2]


@DATEMODES
def test_datetime_column_unchanged(datemode):
    values = [datetime.datetime(2026, 1, 2, 3, 4, 5), datetime.date(2026, 1, 3), None,
              datetime.datetime(1999, 12, 31, 23, 59, 59)]
    table = col_table(values, datemode)
    assert isinstance(table.column_types[0], agate.DateTime)
    assert list(table.columns[0]) == [
        datetime.datetime(2026, 1, 2, 3, 4, 5),
        datetime.datetime(2026, 1, 3, 0, 0, 0),
        None,
        datetime.datetime(1999, 12, 31, 23, 59, 59),
    ]


@DATEMODES
def test_text_column_unchanged(datemode):
    table = col_table(['a', 'b', None, 'c'], datemode)
    assert isinstance(table.column_types[0], agate.Text)
    assert list(table.columns[0]) == ['a', 'b', None, 'c']


@DATEMODES
def test_number_column_unchanged(datemode):
    table = col_table([1.5, 2, None, 4], datemode)
    assert isinstance(table.column_types[0], agate.Number)
    assert list(table.columns[0]) == [Decimal('1.5'), Decimal(2), None, Decimal(4)]


@DATEMODES
def test_boolean_column_unchanged(datemode):
    table = col_table([True, False, None, True], datemode)
    assert isinstance(table.column_types[0], agate.Boolean)
    assert list(table.columns[0]) == [True, False, None, True]


def test_text_and_number_mix_unchanged():
    table = col_table(['a', 3.5, None, 'b'])
    assert isinstance(table.column_types[0], agate.Text)
    assert list(table.columns[0]) == ['a', '3.5', None, 'b']


@DATEMODES
def test_multiple_columns_each_keeps_its_type(datemode):
    d = datetime.date(2026, 1, 2)
    dt = datetime.datetime(2026, 1, 2, 3, 4, 5)
    rows = [
        ['mixed', 'dates', 'words', 'nums', 'both'],
        ['unknown', d, 'a', 1.5, dt],
        [d, d, 'b', 2.5, 'x'],
        [dt, None, 'c', None, d],
        [42.5, d, None, 4, 7],
    ]
    table = load(make_xls(rows, datemode))
    assert table.column_names == ('mixed', 'dates', 'words', 'nums', 'both')
    types = table.column_types
    assert isinstance(types[0], agate.Text)
    assert isinstance(types[1], agate.Date)
    assert isinstance(types[2], agate.Text)
    assert isinstance(types[3], agate.Number)
    assert isinstance(types[4], agate.Text)
    assert list(table.columns['mixed']) == ['unknown', '2026-01-02', '2026-01-02 03:04:05', '42.5']
    assert list(table.columns['dates']) == [d, d, None, d]
    assert list(table.columns['words']) == ['a', 'b', 'c', None]
    assert list(table.columns['nums']) == [Decimal('1.5'), Decimal('2.5'), None, Decimal(4)]
    assert list(table.columns['both']) == ['2026-01-02 03:04:05', 'x', '2026-01-02', '7.0']


# ---------------------------------------------------------------------------
# Caller supplied column types
# ---------------------------------------------------------------------------

@DATEMODES
@pytest.mark.parametrize('position', [0, 1, 2])
def test_date_column_type_with_na(position, datemode):
    days = [datetime.date(2026, 1, 2), datetime.date(2025, 12, 31)]
    values = list(days)
    values.insert(position, 'n/a')
    table = col_table(values, datemode, column_types=[agate.Date()])
    assert isinstance(table.column_types[0], agate.Date)
    expected = list(days)
    expected.insert(position, None)
    assert list(table.columns[0]) == expected


@DATEMODES
def test_date_column_type_with_na_and_empty(datemode):
    table = col_table(['n/a', datetime.date(2026, 1, 2), None, datetime.date(2024, 2, 29)], datemode,
                      column_types=[agate.Date()])
    assert list(table.columns[0]) == [None, datetime.date(2026, 1, 2), None, datetime.date(2024, 2, 29)]


@DATEMODES
def test_datetime_column_type_with_na(datemode):
    table = col_table(['n/a', datetime.datetime(2026, 1, 2, 3, 4, 5), datetime.date(2026, 1, 3)], datemode,
                      column_types=[agate.DateTime()])
    assert isinstance(table.column_types[0], agate.DateTime)
    assert list(table.columns[0]) == [None, datetime.datetime(2026, 1, 2, 3, 4, 5),
                                      datetime.datetime(2026, 1, 3, 0, 0, 0)]


@DATEMODES
def test_explicit_text_type_gives_strings(datemode):
    table = col_table(['x', datetime.date(2026, 1, 2), datetime.datetime(2026, 1, 2, 3, 4, 5)], datemode,
                      column_types=[agate.Text()])
    assert list(table.columns[0]) == ['x', '2026-01-02', '2026-01-02 03:04:05']


# ---------------------------------------------------------------------------
# Loading options
# ---------------------------------------------------------------------------

MIXED_ROWS = [
    ['when'],
    ['unknown'],
    [datetime.date(2026, 1, 2)],
    [datetime.datetime(2026, 1, 2, 3, 4, 5)],
]
MIXED_EXPECTED = ['unknown', '2026-01-02', '2026-01-02 03:04:05']


@DATEMODES
def test_load_from_path(tmp_path, datemode):
    p = tmp_path / 'mixed.xls'
    p.write_bytes(make_xls(MIXED_ROWS, datemode))
    table = agate.Table.from_xls(str(p))
    assert list(table.columns['when']) == MIXED_EXPECTED


@DATEMODES
def test_load_from_open_file(tmp_path, datemode):
    p = tmp_path / 'mixed.xls'
    p.write_bytes(make_xls(MIXED_ROWS, datemode))
    with open(p, 'rb') as f:
        table = agate.Table.from_xls(f)
    assert list(table.columns['when']) == MIXED_EXPECTED


@DATEMODES
def test_sheet_by_name_and_index(datemode):
    first = [['when'], ['a'], [datetime.date(2026, 1, 2)]]
    second = [['when'], [datetime.datetime(2020, 2, 3, 4, 5, 6)], ['b'], [datetime.date(2021, 3, 4)]]
    data = make_book([('First', first), ('Second', second)], datemode)
    assert list(load(data).columns[0]) == ['a', '2026-01-02']
    assert list(load(data, sheet=0).columns[0]) == ['a', '2026-01-02']
    assert list(load(data, sheet=1).columns[0]) == ['2020-02-03 04:05:06', 'b', '2021-03-04']
    assert list(load(data, sheet='Second').columns[0]) == ['2020-02-03 04:05:06', 'b', '2021-03-04']
    assert list(load(data, sheet='First').columns[0]) == ['a', '2026-01-02']


@DATEMODES
def test_multiple_sheets(datemode):
    first = [['when'], ['a'], [datetime.date(2026, 1, 2)]]
    second = [['when'], [datetime.date(2021, 3, 4)], [datetime.date(2021, 3, 5)]]
    data = make_book([('First', first), ('Second', second)], datemode)
    tables = load(data, sheet=['First', 'Second'])
    assert list(tables['First'].columns[0]) == ['a', '2026-01-02']
    assert isinstance(tables['First'].column_types[0], agate.Text)
    assert isinstance(tables['Second'].column_types[0], agate.Date)
    assert list(tables['Second'].columns[0]) == [datetime.date(2021, 3, 4), datetime.date(2021, 3, 5)]


@DATEMODES
def test_skip_lines(datemode):
    rows = [['junk'], ['more junk'], ['when'], ['unknown'], [datetime.date(2026, 1, 2)],
            [datetime.datetime(2026, 1, 2, 3, 4, 5)]]
    table = load(make_xls(rows, datemode), skip_lines=2)
    assert table.column_names == ('when',)
    assert list(table.columns[0]) == MIXED_EXPECTED


@DATEMODES
def test_skipped_rows_do_not_make_column_mixed(datemode):
    rows = [['junk'], ['when'], [datetime.date(2026, 1, 2)], [datetime.date(2026, 1, 3)]]
    table = load(make_xls(rows, datemode), skip_lines=1)
    assert isinstance(table.column_types[0], agate.Date)
    assert list(table.columns[0]) == [datetime.date(2026, 1, 2), datetime.date(2026, 1, 3)]


@DATEMODES
def test_header_false(datemode):
    rows = [['unknown'], [datetime.date(2026, 1, 2)], [datetime.datetime(2026, 1, 2, 3, 4, 5)]]
    table = load(make_xls(rows, datemode), header=False)
    assert table.column_names == ('a',)
    assert list(table.columns[0]) == MIXED_EXPECTED


@DATEMODES
def test_header_false_date_in_first_row(datemode):
    rows = [[datetime.date(2026, 1, 2)], ['unknown'], [datetime.datetime(2026, 1, 2, 3, 4, 5)]]
    table = load(make_xls(rows, datemode), header=False)
    assert list(table.columns[0]) == ['2026-01-02', 'unknown', '2026-01-02 03:04:05']


@DATEMODES
def test_header_false_with_skip_lines(datemode):
    rows = [['junk'], ['unknown'], [datetime.date(2026, 1, 2)], [datetime.datetime(2026, 1, 2, 3, 4, 5)]]
    table = load(make_xls(rows, datemode), header=False, skip_lines=1)
    assert list(table.columns[0]) == MIXED_EXPECTED


@DATEMODES
def test_row_limit_truncates_mixed_column(datemode):
    table = load(make_xls(MIXED_ROWS, datemode), row_limit=2)
    assert list(table.columns[0]) == ['unknown', '2026-01-02']
    table = load(make_xls(MIXED_ROWS, datemode), row_limit=1)
    assert list(table.columns[0]) == ['unknown']
    table = load(make_xls(MIXED_ROWS, datemode), row_limit=50)
    assert list(table.columns[0]) == MIXED_EXPECTED


@DATEMODES
def test_row_limit_cutting_off_text_leaves_date_column(datemode):
    rows = [['when'], [datetime.date(2026, 1, 2)], [datetime.date(2026, 1, 3)], ['later note']]
    table = load(make_xls(rows, datemode), row_limit=2)
    assert isinstance(table.column_types[0], agate.Date)
    assert list(table.columns[0]) == [datetime.date(2026, 1, 2), datetime.date(2026, 1, 3)]


@DATEMODES
def test_skip_lines_and_row_limit_together(datemode):
    rows = [['junk'], ['when'], ['a'], [datetime.date(2026, 1, 2)],
            [datetime.datetime(2026, 1, 2, 3, 4, 5)], [datetime.date(2030, 1, 1)], ['b']]
    table = load(make_xls(rows, datemode), skip_lines=1, row_limit=3)
    assert table.column_names == ('when',)
    assert list(table.columns[0]) == ['a', '2026-01-02', '2026-01-02 03:04:05']


@DATEMODES
def test_header_false_row_limit(datemode):
    rows = [['a'], [datetime.date(2026, 1, 2)], [datetime.date(2026, 1, 3)], ['z']]
    table = load(make_xls(rows, datemode), header=False, row_limit=2)
    assert list(table.columns[0]) == ['a', '2026-01-02']
