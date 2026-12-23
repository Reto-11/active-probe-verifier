import datetime
import io
import struct
from decimal import Decimal

import agate
import pytest

import agateexcel  # noqa: F401

D = datetime.date
DT = datetime.datetime


class Err:
    def __init__(self, code):
        self.code = code


class MidnightWithTimeFormat:
    """A midnight value in a cell using a date and time format."""
    def __init__(self, day):
        self.day = day


def rec(opcode, data=b''):
    return struct.pack('<HH', opcode, len(data)) + data


def bof(kind):
    return rec(0x0809, struct.pack('<HHHHII', 0x0600, kind, 0x0DBB, 0x07CC, 0, 6))


def to_serial(value, datemode):
    if not isinstance(value, DT):
        value = DT(value.year, value.month, value.day)
    epoch = DT(1904, 1, 1) if datemode else DT(1899, 12, 30)
    return (value - epoch).total_seconds() / 86400.0


def cell(r, c, value, datemode):
    # XF indexes: 0 is General, 1 is a date format, 2 is a date and time format
    if value is None:
        return b''
    if isinstance(value, str):
        data = struct.pack('<HHHHB', r, c, 0, len(value), 1) + value.encode('utf-16-le')
        return rec(0x0204, data)
    if isinstance(value, bool):
        return rec(0x0205, struct.pack('<HHHBB', r, c, 0, int(value), 0))
    if isinstance(value, Err):
        return rec(0x0205, struct.pack('<HHHBB', r, c, 0, value.code, 1))
    if isinstance(value, MidnightWithTimeFormat):
        xf, number = 2, to_serial(value.day, datemode)
    elif isinstance(value, DT):
        xf, number = 2, to_serial(value, datemode)
    elif isinstance(value, D):
        xf, number = 1, to_serial(value, datemode)
    else:
        xf, number = 0, value
    return rec(0x0203, struct.pack('<HHHd', r, c, xf, number))


def make_book(sheets, datemode=0):
    """Build a BIFF8 stream from a list of (name, rows)."""
    bodies = []
    for _, rows in sheets:
        body = bof(0x0010)
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                body += cell(r, c, value, datemode)
        bodies.append(body + rec(0x000A))

    def book_globals(offsets):
        out = bof(0x0005)
        out += rec(0x0042, struct.pack('<H', 1200))
        out += rec(0x0022, struct.pack('<H', datemode))
        for fmt in (0, 14, 22):
            out += rec(0x00E0, struct.pack('<HHH', 0, fmt, 0) + bytes(14))
        for (name, _), offset in zip(sheets, offsets):
            data = struct.pack('<iBBBB', offset, 0, 0, len(name), 1) + name.encode('utf-16-le')
            out += rec(0x0085, data)
        return out + rec(0x000A)

    position = len(book_globals([0] * len(sheets)))
    offsets = []
    for body in bodies:
        offsets.append(position)
        position += len(body)
    return book_globals(offsets) + b''.join(bodies)


def load(rows, datemode=0, **kwargs):
    return agate.Table.from_xls(io.BytesIO(make_book([('Sheet1', rows)], datemode)), **kwargs)


def load_column(values, datemode=0, **kwargs):
    return load([['when']] + [[v] for v in values], datemode, **kwargs)


def check_text(table, expected, column=0):
    assert isinstance(table.column_types[column], agate.Text)
    assert list(table.columns[column]) == expected


DAY = D(2026, 1, 2)
MOMENT = DT(2026, 1, 2, 3, 4, 5)


@pytest.mark.parametrize('other, text', [
    ('unknown', 'unknown'),
    (42.5, '42.5'),
    (True, '1'),
    (Err(7), '7'),
], ids=['text', 'number', 'boolean', 'error'])
def test_s1_date_mixed_with_other_kind(other, text):
    check_text(load_column([other, DAY, MOMENT]), [text, '2026-01-02', '2026-01-02 03:04:05'])


@pytest.mark.parametrize('position', [0, 1, 2, 3])
def test_s1_any_position(position):
    values = [DAY, D(2025, 12, 31), MOMENT]
    expected = ['2026-01-02', '2025-12-31', '2026-01-02 03:04:05']
    values.insert(position, 'note')
    expected.insert(position, 'note')
    check_text(load_column(values), expected)


def test_s1_several_mixed_columns():
    table = load([
        ['a', 'b', 'c'],
        [DAY, 'x', 1.5],
        ['y', MOMENT, D(2024, 2, 29)],
    ])
    check_text(table, ['2026-01-02', 'y'], 0)
    check_text(table, ['x', '2026-01-02 03:04:05'], 1)
    check_text(table, ['1.5', '2024-02-29'], 2)


def test_s1_many_kinds_together():
    table = load_column(['x', DAY, 42.5, MOMENT, False, None, D(1999, 12, 31)])
    check_text(table, [
        'x', '2026-01-02', '42.5', '2026-01-02 03:04:05', '0', None, '1999-12-31',
    ])


def test_s2_midnight_has_no_time_whatever_the_format():
    table = load_column(['x', MidnightWithTimeFormat(DAY), MOMENT])
    check_text(table, ['x', '2026-01-02', '2026-01-02 03:04:05'])


@pytest.mark.parametrize('moment, text', [
    (DT(2020, 6, 7, 12, 0, 0), '2020-06-07 12:00:00'),
    (DT(2020, 6, 7, 23, 59, 59), '2020-06-07 23:59:59'),
    (DT(2020, 6, 7, 0, 0, 1), '2020-06-07 00:00:01'),
])
def test_s2_date_with_time(moment, text):
    check_text(load_column([moment, 'x']), [text, 'x'])


@pytest.mark.parametrize('datemode', [0, 1])
def test_s3_date_systems(datemode):
    table = load_column(['x', DAY, MOMENT], datemode)
    check_text(table, ['x', '2026-01-02', '2026-01-02 03:04:05'])


def test_s3_path(tmp_path):
    path = tmp_path / 'mixed.xls'
    path.write_bytes(make_book([('Sheet1', [['when'], ['x'], [DAY]])]))
    check_text(agate.Table.from_xls(str(path)), ['x', '2026-01-02'])


@pytest.mark.parametrize('sheet', ['Second', 1])
def test_s3_single_sheet_selection(sheet):
    data = make_book([
        ('First', [['a'], ['only text']]),
        ('Second', [['when'], ['x'], [DAY]]),
    ])
    check_text(agate.Table.from_xls(io.BytesIO(data), sheet=sheet), ['x', '2026-01-02'])


def test_s3_multiple_sheets():
    data = make_book([
        ('First', [['when'], [MOMENT], ['x']]),
        ('Second', [['when'], ['y'], [DAY]]),
    ])
    tables = agate.Table.from_xls(io.BytesIO(data), sheet=['First', 'Second'])
    check_text(tables['First'], ['2026-01-02 03:04:05', 'x'])
    check_text(tables['Second'], ['y', '2026-01-02'])


def test_s3_skip_lines():
    table = load([['Report'], ['when'], ['x'], [DAY]], skip_lines=1)
    assert table.column_names == ('when',)
    check_text(table, ['x', '2026-01-02'])


def test_s3_no_header():
    check_text(load([[DAY], ['x'], [MOMENT]], header=False),
               ['2026-01-02', 'x', '2026-01-02 03:04:05'])


def test_s3_row_limit():
    check_text(load_column(['x', DAY, MOMENT], row_limit=2), ['x', '2026-01-02'])


def test_s4_requested_datetime_type():
    table = load_column([DAY, 'n/a', MOMENT], column_types=[agate.DateTime()])
    assert isinstance(table.column_types[0], agate.DateTime)
    assert list(table.columns[0]) == [DT(2026, 1, 2), None, MOMENT]


def test_s4_requested_date_type():
    table = load_column(['n/a', DAY, D(2025, 12, 31)], column_types=[agate.Date()])
    assert isinstance(table.column_types[0], agate.Date)
    assert list(table.columns[0]) == [None, DAY, D(2025, 12, 31)]


def test_s5_plain_number_like_a_serial_is_not_a_date():
    table = load_column([DAY, 46024.0, 42.5, '46024', 'x'])
    check_text(table, ['2026-01-02', '46024.0', '42.5', '46024', 'x'])


def test_s5_empty_cells_in_mixed_column_are_null():
    table = load([['when', 'id'], [None, 1], ['x', 2], [None, 3], [DAY, 4]])
    check_text(table, [None, 'x', None, '2026-01-02'])


@pytest.mark.parametrize('datemode', [0, 1])
def test_s5_date_only_column(datemode):
    table = load([['when', 'id'], [DAY, 1], [None, 2], [D(2025, 12, 31), 3]], datemode)
    assert isinstance(table.column_types[0], agate.Date)
    assert list(table.columns[0]) == [DAY, None, D(2025, 12, 31)]


def test_s5_datetime_only_column():
    table = load([['when', 'id'], [MOMENT, 1], [None, 2], [DAY, 3]])
    assert isinstance(table.column_types[0], agate.DateTime)
    assert list(table.columns[0]) == [MOMENT, None, DT(2026, 1, 2)]


def test_s5_columns_without_dates():
    table = load([
        ['number', 'text', 'boolean', 'mixed'],
        [1.5, 'x', True, 'y'],
        [46024, 'z', False, 42.5],
    ])
    expected_types = [agate.Number, agate.Text, agate.Boolean, agate.Text]
    for actual, expected in zip(table.column_types, expected_types):
        assert isinstance(actual, expected)
    assert [tuple(row) for row in table.rows] == [
        (Decimal('1.5'), 'x', True, 'y'),
        (Decimal('46024'), 'z', False, '42.5'),
    ]
