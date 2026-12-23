import io
import struct

import agate
import agateexcel  # noqa: F401


def rec(opcode, data=b''):
    return struct.pack('<HH', opcode, len(data)) + data


def bof(kind):
    return rec(0x0809, struct.pack('<HHHHII', 0x0600, kind, 0x0DBB, 0x07CC, 0, 6))


def make_xls(rows):
    body = bof(0x0010)
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            if isinstance(value, str):
                data = struct.pack('<HHHHB', r, c, 0, len(value), 1) + value.encode('utf-16-le')
                body += rec(0x0204, data)
            else:
                body += rec(0x0203, struct.pack('<HHHd', r, c, 1, float(value)))
    body += rec(0x000A)

    def book_globals(offset):
        out = bof(0x0005) + rec(0x0042, struct.pack('<H', 1200))
        out += rec(0x0022, struct.pack('<H', 0))
        for fmt in (0, 14):
            out += rec(0x00E0, struct.pack('<HHH', 0, fmt, 0) + bytes(14))
        name = 'Sheet1'
        out += rec(0x0085, struct.pack('<iBBBB', offset, 0, 0, len(name), 1) + name.encode('utf-16-le'))
        return out + rec(0x000A)

    return book_globals(len(book_globals(0))) + body


def test_s1_early_1900_date_mixed_with_text():
    # Serial 15 in the 1900 date system is shown by Excel as 1900-01-15
    data = make_xls([['when'], ['x'], [15]])
    table = agate.Table.from_xls(io.BytesIO(data))
    assert isinstance(table.column_types[0], agate.Text)
    assert list(table.columns['when']) == ['x', '1900-01-15']
