import datetime
import io
import struct
from decimal import Decimal

import agate
import agateexcel  # noqa: F401

XF_GENERAL = 0
XF_DATE = 1
XF_DATETIME = 2
XF_DMY = 3

EPOCH_1900 = datetime.datetime(1899, 12, 30)
EPOCH_1904 = datetime.datetime(1904, 1, 1)

D = datetime.date
DT = datetime.datetime


class Err(object):
    def __init__(self, code=0x07):
        self.code = code


class Fmt(object):
    def __init__(self, value, xf):
        self.value = value
        self.xf = xf


def rec(opcode, data=b''):
    return struct.pack('<HH', opcode, len(data)) + data


def bof(kind):
    return rec(0x0809, struct.pack('<HHHHII', 0x0600, kind, 0x0DBB, 0x07CC, 0, 6))


def serial(value, datemode):
    epoch = EPOCH_1904 if datemode else EPOCH_1900
    if not isinstance(value, datetime.datetime):
        value = datetime.datetime(value.year, value.month, value.day)
    delta = value - epoch
    return delta.days + delta.seconds / 86400.0


def sheet_stream(rows, datemode):
    body = bof(0x0010)
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            xf = None
            if isinstance(value, Fmt):
                xf = value.xf
                value = value.value
            if value is None:
                continue
            if isinstance(value, str):
                data = struct.pack('<HHHHB', r, c, XF_GENERAL, len(value), 1) + value.encode('utf-16-le')
                body += rec(0x0204, data)
            elif isinstance(value, Err):
                body += rec(0x0205, struct.pack('<HHHBB', r, c, XF_GENERAL, value.code, 1))
            elif isinstance(value, bool):
                body += rec(0x0205, struct.pack('<HHHBB', r, c, XF_GENERAL, int(value), 0))
            elif isinstance(value, (int, float)):
                body += rec(0x0203, struct.pack('<HHHd', r, c, XF_GENERAL, float(value)))
            elif isinstance(value, datetime.datetime):
                xf = XF_DATETIME if xf is None else xf
                body += rec(0x0203, struct.pack('<HHHd', r, c, xf, serial(value, datemode)))
            elif isinstance(value, datetime.date):
                xf = XF_DATE if xf is None else xf
                body += rec(0x0203, struct.pack('<HHHd', r, c, xf, serial(value, datemode)))
            else:
                raise TypeError(value)
    return body + rec(0x000A)


def make_xls(sheets, datemode=0):
    if not isinstance(sheets, dict):
        sheets = {'Sheet1': sheets}
    bodies = [(name, sheet_stream(rows, datemode)) for name, rows in sheets.items()]

    def book_globals(offsets):
        out = bof(0x0005) + rec(0x0042, struct.pack('<H', 1200))
        out += rec(0x0022, struct.pack('<H', datemode))
        for fmt in (0, 14, 22, 15):
            out += rec(0x00E0, struct.pack('<HHH', 0, fmt, 0) + bytes(14))
        for (name, _), off in zip(bodies, offsets):
            out += rec(0x0085, struct.pack('<iBBBB', off, 0, 0, len(name), 1) + name.encode('utf-16-le'))
        return out + rec(0x000A)

    pos = len(book_globals([0] * len(bodies)))
    offsets = []
    for _, b in bodies:
        offsets.append(pos)
        pos += len(b)
    return book_globals(offsets) + b''.join(b for _, b in bodies)


def load(rows, datemode=0, **kwargs):
    return agate.Table.from_xls(io.BytesIO(make_xls(rows, datemode)), **kwargs)


def col(table, name):
    return list(table.columns[name])


def test_s1_dates_at_every_position():
    rows = [['when'], [D(2026, 1, 2)], ['unknown'], [D(2025, 12, 31)], [D(2024, 2, 29)], ['later'], [DT(2026, 1, 2, 3, 4, 5)]]
    table = load(rows)
    assert isinstance(table.column_types[0], agate.Text)
    assert col(table, 'when') == ['2026-01-02', 'unknown', '2025-12-31', '2024-02-29', 'later', '2026-01-02 03:04:05']


def test_s1_issue_example():
    rows = [['when'], ['unknown'], [D(2026, 1, 2)], [DT(2026, 1, 2, 3, 4, 5)]]
    table = load(rows)
    assert col(table, 'when') == ['unknown', '2026-01-02', '2026-01-02 03:04:05']


def test_s1_mixed_with_number_only():
    rows = [['when'], [D(2026, 1, 2)], [42.5], [DT(2026, 1, 2, 3, 4, 5)]]
    table = load(rows)
    assert isinstance(table.column_types[0], agate.Text)
    assert col(table, 'when') == ['2026-01-02', '42.5', '2026-01-02 03:04:05']


def test_s1_mixed_with_boolean_only():
    rows = [['when'], [True], [D(2026, 1, 2)], [False], [DT(2020, 5, 6, 7, 8, 9)]]
    table = load(rows)
    assert isinstance(table.column_types[0], agate.Text)
    values = col(table, 'when')
    assert values[1] == '2026-01-02'
    assert values[3] == '2020-05-06 07:08:09'


def test_s1_mixed_with_error_only():
    rows = [['when'], [Err(0x07)], [D(2026, 1, 2)], [DT(2020, 5, 6, 7, 8, 9)]]
    table = load(rows)
    assert isinstance(table.column_types[0], agate.Text)
    values = col(table, 'when')
    assert values[1:] == ['2026-01-02', '2020-05-06 07:08:09']


def test_s1_all_kinds_in_one_column():
    rows = [['when'], ['note'], [D(2026, 1, 2)], [42.5], [DT(2019, 7, 8, 9, 10, 11)], [True], [D(2001, 1, 1)], [Err(0x2A)], [DT(2030, 12, 31, 23, 59, 59)]]
    table = load(rows)
    values = col(table, 'when')
    assert values[1] == '2026-01-02'
    assert values[3] == '2019-07-08 09:10:11'
    assert values[5] == '2001-01-01'
    assert values[7] == '2030-12-31 23:59:59'
    assert values[0] == 'note'
    assert values[2] == '42.5'


def test_s1_several_mixed_columns():
    rows = [
        ['a', 'b', 'c'],
        ['x', D(2026, 1, 2), 'plain'],
        [D(2025, 3, 4), 'y', 'text'],
        [DT(2025, 3, 4, 5, 6, 7), 1.5, 'more'],
    ]
    table = load(rows)
    assert col(table, 'a') == ['x', '2025-03-04', '2025-03-04 05:06:07']
    assert col(table, 'b') == ['2026-01-02', 'y', '1.5']
    assert col(table, 'c') == ['plain', 'text', 'more']
    for t in table.column_types:
        assert isinstance(t, agate.Text)


def test_s1_repeated_same_date():
    rows = [['when'], ['unknown']] + [[D(2026, 1, 2)] for _ in range(5)] + [['end']]
    table = load(rows)
    assert col(table, 'when') == ['unknown'] + ['2026-01-02'] * 5 + ['end']


def test_s1_long_column():
    base = DT(2020, 1, 1)
    rows = [['when']]
    expected = []
    for i in range(150):
        if i % 3 == 0:
            rows.append(['row%d' % i])
            expected.append('row%d' % i)
        elif i % 3 == 1:
            d = (base + datetime.timedelta(days=i)).date()
            rows.append([d])
            expected.append(d.strftime('%Y-%m-%d'))
        else:
            dt = base + datetime.timedelta(days=i, hours=12, minutes=30, seconds=15)
            rows.append([dt])
            expected.append(dt.strftime('%Y-%m-%d %H:%M:%S'))
    table = load(rows)
    assert col(table, 'when') == expected


def test_s2_midnight_in_datetime_format():
    rows = [['when'], ['unknown'], [Fmt(DT(2026, 1, 2), XF_DATETIME)]]
    table = load(rows)
    assert col(table, 'when') == ['unknown', '2026-01-02']


def test_s2_midnight_in_other_date_format():
    rows = [['when'], ['unknown'], [Fmt(D(2026, 1, 2), XF_DMY)], [Fmt(D(1999, 12, 31), XF_DATE)]]
    table = load(rows)
    assert col(table, 'when') == ['unknown', '2026-01-02', '1999-12-31']


def test_s2_time_in_date_only_format():
    rows = [['when'], ['unknown'], [Fmt(DT(2026, 1, 2, 3, 4, 5), XF_DATE)]]
    table = load(rows)
    assert col(table, 'when') == ['unknown', '2026-01-02 03:04:05']


def test_s2_zero_padding_and_edges():
    rows = [['when'], ['unknown'], [DT(2000, 2, 29, 23, 59, 59)], [DT(1950, 3, 4, 0, 0, 1)], [D(1905, 6, 7)], [DT(2026, 1, 2, 1, 2, 3)]]
    table = load(rows)
    assert col(table, 'when') == ['unknown', '2000-02-29 23:59:59', '1950-03-04 00:00:01', '1905-06-07', '2026-01-02 01:02:03']


def test_s3_1904_mixed():
    rows = [['when'], ['unknown'], [D(2026, 1, 2)], [DT(2026, 1, 2, 3, 4, 5)], [42.5]]
    table = load(rows, datemode=1)
    assert isinstance(table.column_types[0], agate.Text)
    assert col(table, 'when') == ['unknown', '2026-01-02', '2026-01-02 03:04:05', '42.5']


def test_s3_1904_midnight_in_datetime_format():
    rows = [['when'], ['x'], [Fmt(DT(2010, 10, 10), XF_DATETIME)], [Fmt(DT(2010, 10, 10, 10, 10, 10), XF_DATE)]]
    table = load(rows, datemode=1)
    assert col(table, 'when') == ['x', '2010-10-10', '2010-10-10 10:10:10']


def test_s3_alternating_date_systems():
    rows = [['when'], ['unknown'], [D(2026, 1, 2)], [DT(2026, 1, 2, 3, 4, 5)]]
    expected = ['unknown', '2026-01-02', '2026-01-02 03:04:05']
    for mode in (1, 0, 1, 0):
        assert col(load(rows, datemode=mode), 'when') == expected


def test_s3_path_and_open_file(tmp_path):
    rows = [['when'], ['unknown'], [D(2026, 1, 2)], [DT(2026, 1, 2, 3, 4, 5)]]
    p = tmp_path / 'mixed.xls'
    p.write_bytes(make_xls(rows))
    expected = ['unknown', '2026-01-02', '2026-01-02 03:04:05']
    assert col(agate.Table.from_xls(str(p)), 'when') == expected
    with open(str(p), 'rb') as f:
        assert col(agate.Table.from_xls(f), 'when') == expected


def test_s3_sheet_by_name_and_index():
    data = make_xls({
        'First': [['a'], ['only text']],
        'Second': [['when'], ['unknown'], [D(2026, 1, 2)], [DT(2026, 1, 2, 3, 4, 5)]],
    })
    expected = ['unknown', '2026-01-02', '2026-01-02 03:04:05']
    assert col(agate.Table.from_xls(io.BytesIO(data), sheet='Second'), 'when') == expected
    assert col(agate.Table.from_xls(io.BytesIO(data), sheet=1), 'when') == expected


def test_s3_multiple_sheets_1904():
    data = make_xls({
        'A': [['when'], ['unknown'], [D(2026, 1, 2)]],
        'B': [['other'], [DT(2011, 2, 3, 4, 5, 6)], [7.5]],
    }, datemode=1)
    tables = agate.Table.from_xls(io.BytesIO(data), sheet=['A', 'B'])
    assert col(tables['A'], 'when') == ['unknown', '2026-01-02']
    assert col(tables['B'], 'other') == ['2011-02-03 04:05:06', '7.5']


def test_s3_skip_lines():
    rows = [['title'], ['junk'], ['when'], ['unknown'], [D(2026, 1, 2)], [DT(2026, 1, 2, 3, 4, 5)]]
    table = load(rows, skip_lines=2)
    assert table.column_names == ('when',)
    assert col(table, 'when') == ['unknown', '2026-01-02', '2026-01-02 03:04:05']


def test_s3_header_false():
    rows = [['when'], [D(2026, 1, 2)], [DT(2026, 1, 2, 3, 4, 5)]]
    table = load(rows, header=False)
    assert isinstance(table.column_types[0], agate.Text)
    assert list(table.columns[0]) == ['when', '2026-01-02', '2026-01-02 03:04:05']


def test_s3_row_limit():
    rows = [['when'], ['unknown'], [D(2026, 1, 2)], [DT(2026, 1, 2, 3, 4, 5)], [D(2027, 1, 1)]]
    table = load(rows, row_limit=3)
    assert col(table, 'when') == ['unknown', '2026-01-02', '2026-01-02 03:04:05']


def test_s3_skip_lines_row_limit_header_false_1904():
    rows = [['junk'], ['x'], [D(2026, 1, 2)], [DT(2026, 1, 2, 3, 4, 5)], ['tail']]
    table = load(rows, datemode=1, skip_lines=1, header=False, row_limit=3)
    assert list(table.columns[0]) == ['x', '2026-01-02', '2026-01-02 03:04:05']


def test_s3_row_limit_excluding_text_keeps_date_column():
    rows = [['when'], [D(2026, 1, 2)], [D(2026, 1, 3)], ['unknown']]
    table = load(rows, row_limit=2)
    assert isinstance(table.column_types[0], agate.Date)
    assert col(table, 'when') == [D(2026, 1, 2), D(2026, 1, 3)]


def test_s4_date_column_type():
    rows = [['when'], ['n/a'], [D(2026, 1, 2)], [D(1999, 12, 31)]]
    table = load(rows, column_types=[agate.Date()])
    assert col(table, 'when') == [None, D(2026, 1, 2), D(1999, 12, 31)]


def test_s4_datetime_column_type():
    rows = [['when'], [DT(2026, 1, 2, 3, 4, 5)], ['n/a'], [DT(1999, 12, 31, 23, 59, 59)]]
    table = load(rows, column_types=[agate.DateTime()])
    assert col(table, 'when') == [DT(2026, 1, 2, 3, 4, 5), None, DT(1999, 12, 31, 23, 59, 59)]


def test_s4_1904_date_column_type():
    rows = [['when'], ['n/a'], [D(2026, 1, 2)], [Fmt(D(2010, 10, 10), XF_DATETIME)]]
    table = load(rows, datemode=1, column_types=[agate.Date()])
    assert col(table, 'when') == [None, D(2026, 1, 2), D(2010, 10, 10)]


def test_s4_type_tester_force():
    rows = [['when'], ['n/a'], [D(2026, 1, 2)], [D(2026, 3, 4)]]
    tester = agate.TypeTester(force={'when': agate.Date()})
    table = load(rows, column_types=tester)
    assert col(table, 'when') == [None, D(2026, 1, 2), D(2026, 3, 4)]


def test_s4_typed_with_other_columns():
    rows = [['when', 'note'], ['n/a', 'a'], [D(2026, 1, 2), D(2020, 2, 2)], [D(2026, 1, 3), 'c']]
    table = load(rows, row_limit=3, column_types=[agate.Date(), agate.Text()])
    assert col(table, 'when') == [None, D(2026, 1, 2), D(2026, 1, 3)]
    assert col(table, 'note') == ['a', '2020-02-02', 'c']


def test_s5_mixed_empty_cells_null():
    rows = [['when', 'other'], ['unknown', 'x'], [None, 'y'], [D(2026, 1, 2), 'z'], [None, 'w']]
    table = load(rows)
    assert isinstance(table.column_types[0], agate.Text)
    assert col(table, 'when') == ['unknown', None, '2026-01-02', None]


def test_s5_numbers_keep_values():
    rows = [['when'], [42.5], [D(2026, 1, 2)], [7.0], ['text']]
    table = load(rows)
    assert col(table, 'when') == ['42.5', '2026-01-02', '7.0', 'text']


def test_s5_date_only_column_with_empty():
    rows = [['when', 'other'], [D(2026, 1, 2), 'a'], [None, 'b'], [D(2026, 1, 3), 'c']]
    table = load(rows)
    assert isinstance(table.column_types[0], agate.Date)
    assert col(table, 'when') == [D(2026, 1, 2), None, D(2026, 1, 3)]


def test_s5_datetime_only_column():
    rows = [['when'], [DT(2026, 1, 2, 3, 4, 5)], [D(2026, 1, 3)]]
    table = load(rows)
    assert isinstance(table.column_types[0], agate.DateTime)
    assert col(table, 'when') == [DT(2026, 1, 2, 3, 4, 5), DT(2026, 1, 3)]


def test_s5_1904_date_only_column():
    rows = [['when'], [D(2026, 1, 2)], [D(1999, 12, 31)]]
    table = load(rows, datemode=1)
    assert isinstance(table.column_types[0], agate.Date)
    assert col(table, 'when') == [D(2026, 1, 2), D(1999, 12, 31)]


def test_s5_columns_without_dates():
    rows = [['num', 'txt', 'flag'], [42.5, 'a', True], [7, 'b', False]]
    table = load(rows)
    assert isinstance(table.column_types[0], agate.Number)
    assert isinstance(table.column_types[1], agate.Text)
    assert isinstance(table.column_types[2], agate.Boolean)
    assert col(table, 'num') == [Decimal('42.5'), Decimal('7')]
    assert col(table, 'txt') == ['a', 'b']
    assert col(table, 'flag') == [True, False]


def test_s5_date_only_next_to_mixed_and_repeated_loads():
    rows = [['pure', 'mixed'], [D(2026, 1, 2), 'unknown'], [D(2026, 1, 3), D(2026, 1, 4)]]
    for _ in range(2):
        table = load(rows)
        assert isinstance(table.column_types[0], agate.Date)
        assert isinstance(table.column_types[1], agate.Text)
        assert col(table, 'pure') == [D(2026, 1, 2), D(2026, 1, 3)]
        assert col(table, 'mixed') == ['unknown', '2026-01-04']
    only = load([['when'], [D(2026, 5, 6)]])
    assert isinstance(only.column_types[0], agate.Date)
    assert col(only, 'when') == [D(2026, 5, 6)]
