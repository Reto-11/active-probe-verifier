import decimal
from decimal import Decimal

import pytest

from unicode_rbnf.decimal_format import format_decimal


def _reference(value, max_dec, min_dec, int_min=1, group=None):
    """Independent reference implementation (exact decimal arithmetic)."""
    with decimal.localcontext() as ctx:
        ctx.prec = 200
        if isinstance(value, float):
            d = Decimal(repr(value))
        else:
            d = Decimal(value)
        q = d.quantize(Decimal(1).scaleb(-max_dec), rounding=decimal.ROUND_HALF_EVEN)
        neg = q < 0
        s = format(abs(q), "f")
    if "." in s:
        ip, fp = s.split(".")
    else:
        ip, fp = s, ""
    fp = fp.ljust(max_dec, "0")
    fp = fp.rstrip("0")
    fp = fp.ljust(min_dec, "0")
    ip = ip.zfill(int_min)
    if group:
        p, sec = group
        parts = [ip[-p:]]
        rest = ip[:-p]
        while rest:
            parts.append(rest[-sec:])
            rest = rest[:-sec]
        if len(ip) > p:
            ip = ",".join(reversed(parts))
    out = ip + ("." + fp if fp else "")
    if neg:
        out = "-" + out
    return out


# ---------- reported cases ----------

def test_issue_optional_digit_kept():
    assert format_decimal(1.5, "#,##0.#") == "1.5"


def test_issue_optional_digit_dropped_for_whole():
    assert format_decimal(1.0, "#,##0.#") == "1"


def test_issue_float_tie_005():
    assert format_decimal(0.05, "#,##0.0") == "0.0"


def test_issue_float_tie_015():
    assert format_decimal(0.15, "#,##0.0") == "0.2"


def test_issue_string_input():
    assert format_decimal("1.25", "0.0") == "1.2"


def test_issue_big_int_preserved():
    assert format_decimal(12345678901234567890, "0") == "12345678901234567890"


# ---------- optional / required digits ----------

@pytest.mark.parametrize(
    "value,pattern,expected",
    [
        (1.25, "0.0#", "1.25"),
        (1.5, "0.0#", "1.5"),
        (1.0, "0.0#", "1.0"),
        (1.001, "0.0#", "1.0"),
        (1.2, "0.0#", "1.2"),
        (1.5, "0.00", "1.50"),
        (2, "0.00", "2.00"),
        (0, "0.0", "0.0"),
        (0.0, "0.#", "0"),
        (1.10, "0.###", "1.1"),
        (1.123456, "0.###", "1.123"),
        (3.14159, "#,##0.##", "3.14"),
        (100, "#,##0.##", "100"),
    ],
)
def test_optional_and_required_places(value, pattern, expected):
    assert format_decimal(value, pattern) == expected


def test_no_dangling_point():
    assert "." not in format_decimal(2.04, "0.#")
    assert "." not in format_decimal(7, "0.##")


# ---------- rounding: ties to even ----------

@pytest.mark.parametrize(
    "value,pattern,expected",
    [
        (0.5, "0", "0"),
        (1.5, "0", "2"),
        (2.5, "0", "2"),
        (3.5, "0", "4"),
        (0.25, "0.0", "0.2"),
        (0.35, "0.0", "0.4"),
        (2.675, "0.00", "2.68"),
        (1.005, "0.00", "1.00"),
        (1.255, "0.00", "1.26"),
        (1.245, "0.00", "1.24"),
        (0.125, "0.00", "0.12"),
        (0.375, "0.00", "0.38"),
    ],
)
def test_float_ties_use_printed_value(value, pattern, expected):
    assert format_decimal(value, pattern) == expected


@pytest.mark.parametrize(
    "value,pattern,expected",
    [
        (-0.5, "0", "0"),
        (-1.5, "0", "-2"),
        (-2.5, "0", "-2"),
        (-0.15, "0.0", "-0.2"),
        (-0.25, "0.0", "-0.2"),
        (-1234.5, "#,##0", "-1,234"),
        (-1235.5, "#,##0", "-1,236"),
        (-1234.56, "#,##0.0", "-1,234.6"),
    ],
)
def test_negative_rounding(value, pattern, expected):
    assert format_decimal(value, pattern) == expected


def test_non_tie_rounds_to_nearest():
    assert format_decimal(0.51, "0") == "1"
    assert format_decimal(0.49, "0") == "0"
    assert format_decimal(1.26, "0.0") == "1.3"
    assert format_decimal(1.24, "0.0") == "1.2"


def test_carry_propagates():
    assert format_decimal(9.99, "0.0") == "10.0"
    assert format_decimal(999.96, "#,##0.0") == "1,000.0"
    assert format_decimal(0.96, "0.#") == "1"
    assert format_decimal(99.5, "0") == "100"


def test_negative_zero_has_no_sign():
    assert format_decimal(-0.04, "0.0") == "0.0"
    assert format_decimal(-0.05, "0.0") == "0.0"
    assert format_decimal(-0.4, "0") == "0"
    assert format_decimal(-0.0, "0.0") == "0.0"
    assert format_decimal(-0.04, "0.#") == "0"


# ---------- input types ----------

def test_decimal_input_tie():
    assert format_decimal(Decimal("0.125"), "0.00") == "0.12"
    assert format_decimal(Decimal("0.135"), "0.00") == "0.14"
    assert format_decimal(Decimal("-0.125"), "0.00") == "-0.12"


def test_decimal_exponent_form():
    assert format_decimal(Decimal("2.5E+3"), "0") == "2500"
    assert format_decimal(Decimal("1E+30"), "0") == "1" + "0" * 30


def test_string_inputs():
    assert format_decimal("1.35", "0.0") == "1.4"
    assert format_decimal("-1.25", "0.0") == "-1.2"
    assert format_decimal("2", "0.0") == "2.0"
    assert format_decimal("1234567.5", "#,##0") == "1,234,568"


def test_string_not_tie_with_many_digits():
    assert format_decimal("0." + "5" + "0" * 30 + "1", "0") == "1"
    assert format_decimal("0." + "5" + "0" * 30, "0") == "0"
    assert format_decimal("1." + "5" + "0" * 30, "0") == "2"
    assert format_decimal("0.4" + "9" * 30, "0") == "0"


def test_long_string_digits_preserved():
    s = "123456789012345678901234567890.125"
    assert format_decimal(s, "0.00") == "123456789012345678901234567890.12"
    assert format_decimal(s, "0.000") == s


def test_decimal_high_precision_preserved():
    d = Decimal("12345678901234567890123.456789012345678901")
    assert format_decimal(d, "0.000000000000000000") == "12345678901234567890123.456789012345678901"
    assert format_decimal(d, "0.#") == "12345678901234567890123.5"


def test_int_input():
    assert format_decimal(5, "0.00") == "2".replace("2", "5.00")
    assert format_decimal(-7, "0") == "-7"


# ---------- large / small ----------

def test_big_ints():
    assert format_decimal(12345678901234567890, "#,##0") == "12,345,678,901,234,567,890"
    assert format_decimal(10**40 + 5, "0") == "1" + "0" * 39 + "5"
    assert format_decimal(-(10**30) - 1, "0") == "-1" + "0" * 29 + "1"
    assert format_decimal(12345678901234567890, "0.00") == "12345678901234567890.00"
    assert format_decimal(12345678901234567890, "0.#") == "12345678901234567890"


def test_float_1e23_is_one_followed_by_zeros():
    assert format_decimal(1e23, "0") == "1" + "0" * 23
    assert format_decimal(1e23, "0.0") == "1" + "0" * 23 + ".0"
    assert format_decimal(1e23, "#,##0") == "100,000,000,000,000,000,000,000"


def test_large_float_uses_shortest_repr():
    assert format_decimal(1.2345678901234567e22, "0") == "12345678901234567000000"
    assert format_decimal(1e16, "0") == "10000000000000000"


def test_tiny_floats():
    assert format_decimal(1e-7, "0.00000000") == "0.00000010"
    assert format_decimal(1.5e-7, "0.0000000") == "0.0000002"
    assert format_decimal(2.5e-7, "0.0000000") == "0.0000002"
    assert format_decimal(1e-7, "0.##") == "0"
    assert format_decimal(1e-7, "0.0") == "0.0"


def test_many_decimal_places():
    assert format_decimal("0.1234567890123456789012345", "0.#########################") == "0.1234567890123456789012345"


# ---------- unchanged behaviour ----------

@pytest.mark.parametrize(
    "value,pattern,expected",
    [
        (1234567, "#,##0", "1,234,567"),
        (999, "#,##0", "999"),
        (1000, "#,##0", "1,000"),
        (1234567.891, "#,##0.00", "1,234,567.89"),
        (1234567, "#,##,##0", "12,34,567"),
        (123456789, "#,##,##0", "12,34,56,789"),
        (12345, "#,##,##0", "12,345"),
        (1234567.5, "#,##,##0", "12,34,568"),
        (-1234567, "#,##,##0", "-12,34,567"),
        (-1234567, "#,##0", "-1,234,567"),
        (5, "000", "005"),
        (5, "00", "05"),
        (123, "00", "123"),
        (5.5, "00.0", "05.5"),
        (7, "0", "7"),
        (-5, "0.0", "-5.0"),
    ],
)
def test_grouping_padding_sign(value, pattern, expected):
    assert format_decimal(value, pattern) == expected


# ---------- cross-check against reference ----------

_VALUES = [
    0, 1, -1, 0.5, 1.5, 2.5, -2.5, 0.05, 0.15, 0.25, 0.35, 1.005, 2.675,
    -0.05, -0.15, 1234.5, 1234.567, -9876.54321, 0.001, 0.0005, 99.995,
    999999.5, 1e10, 1e-5, 123456789.125, "1.25", "-3.375", "0.0625",
    Decimal("2.5"), Decimal("-0.125"), Decimal("1000.0050"), 10**25 + 12345,
]
_PATTERNS = [
    ("0", 0, 0, 1, None),
    ("0.0", 1, 1, 1, None),
    ("0.00", 2, 2, 1, None),
    ("0.#", 1, 0, 1, None),
    ("0.##", 2, 0, 1, None),
    ("0.0#", 2, 1, 1, None),
    ("#,##0", 0, 0, 1, (3, 3)),
    ("#,##0.00", 2, 2, 1, (3, 3)),
    ("#,##0.0#", 2, 1, 1, (3, 3)),
    ("#,##0.###", 3, 0, 1, (3, 3)),
    ("#,##,##0.#", 1, 0, 1, (3, 2)),
]


@pytest.mark.parametrize("pattern,mx,mn,im,grp", _PATTERNS)
@pytest.mark.parametrize("value", _VALUES, ids=repr)
def test_matches_reference(value, pattern, mx, mn, im, grp):
    expected = _reference(value, mx, mn, im, grp)
    if expected.lstrip("-").replace(",", "").replace(".", "").strip("0") == "":
        expected = expected.lstrip("-")
    assert format_decimal(value, pattern) == expected
