import datetime
import io
import struct

import agate
import agateexcel  # noqa: F401


def rec(opcode, data=b''):
    return struct.pack('<HH', opcode, len(data)) + data


def make_xls(rows):
    """Build a one-sheet BIFF8 stream from rows of text and date cells."""
    def bof(kind):
        return rec(0x0809, struct.pack('<HHHHII', 0x0600, kind, 0x0DBB, 0x07CC, 0, 6))

    def book_globals(offset):
        out = bof(0x0005) + rec(0x0042, struct.pack('<H', 1200))
        for fmt in (0, 14):
            out += rec(0x00E0, struct.pack('<HHH', 0, fmt, 0) + bytes(14))
        name = 'Sheet1'
        out += rec(0x0085, struct.pack('<iBBBB', offset, 0, 0, len(name), 1) + name.encode('utf-16-le'))
        return out + rec(0x000A)

    body = bof(0x0010)
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            if isinstance(value, str):
                data = struct.pack('<HHHHB', r, c, 0, len(value), 1) + value.encode('utf-16-le')
                body += rec(0x0204, data)
            else:
                serial = (value - datetime.date(1899, 12, 30)).days
                body += rec(0x0203, struct.pack('<HHHd', r, c, 1, serial))
    body += rec(0x000A)
    return book_globals(len(book_globals(0))) + body


def test_dates_mixed_with_text():
    data = make_xls([['when'], ['unknown'], [datetime.date(2026, 1, 2)]])
    table = agate.Table.from_xls(io.BytesIO(data))
    assert table.column_names == ('when',)
    assert isinstance(table.column_types[0], agate.Text)
    assert list(table.columns['when']) == ['unknown', '2026-01-02']
