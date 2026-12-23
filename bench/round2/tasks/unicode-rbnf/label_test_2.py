import decimal
from decimal import Decimal

import pytest

from unicode_rbnf.decimal_format import format_decimal


# ---------------- S1: optional '#' places ----------------

@pytest.mark.parametrize(
    "value, pattern, expected",
    [
        (1.5, "#,##0.#", "1.5"),
        (1.0, "#,##0.#", "1"),
        (1.25, "0.##", "1.25"),
        (1.2, "0.##", "1.2"),
        (0.5, "0.###", "0.5"),
        (1234.5, "#,##0.##", "1,234.5"),
    ],
)
def test_s1_optional_places_shown_up_to_last_nonzero(value, pattern, expected):
    assert format_decimal(value, pattern) == expected


@pytest.mark.parametrize(
    "value, pattern, expected",
    [
        (1.004, "0.##", "1"),
        (1.996, "0.##", "2"),
        (0.96, "0.#", "1"),
        (1.05, "0.#", "1"),
        (Decimal("1.50"), "0.##", "1.5"),
        ("1.20", "0.##", "1.2"),
    ],
)
def test_s1_trailing_zeros_of_rounded_value_dropped(value, pattern, expected):
    assert format_decimal(value, pattern) == expected


@pytest.mark.parametrize(
    "value, pattern, expected",
    [
        (10, "0.##", "10"),
        (100, "0.##", "100"),
        (100.0, "#,##0.#", "100"),
        ("100", "0.##", "100"),
        (1000, "#,##0.##", "1,000"),
        (15, "#,##0.#", "15"),
    ],
)
def test_s1_integer_zeros_not_stripped_when_point_dropped(value, pattern, expected):
    assert format_decimal(value, pattern) == expected


def test_s1_zero_with_optional_places():
    assert format_decimal(0, "#,##0.#") == "0"
    assert format_decimal(0.0, "0.##") == "0"
    assert format_decimal(1e-7, "0.#") == "0"


def test_s1_negative_optional_places():
    assert format_decimal(-1.5, "#,##0.#") == "-1.5"
    assert format_decimal(-1.0, "#,##0.#") == "-1"
    assert format_decimal(-2.004, "0.##") == "-2"


def test_s1_many_optional_places():
    assert format_decimal(1 / 3, "0.##########") == "0.3333333333"
    assert format_decimal(0.1, "0." + "#" * 20) == "0.1"


# ---------------- S2: required '0' places ----------------

@pytest.mark.parametrize(
    "value, pattern, expected",
    [
        (0.05, "#,##0.0", "0.0"),
        (1, "0.00", "1.00"),
        (7, "0.00", "7.00"),
        (0, "0.0", "0.0"),
        (1e-7, "0.0", "0.0"),
        (Decimal("3"), "0.000", "3.000"),
        ("3", "0.000", "3.000"),
    ],
)
def test_s2_required_places_always_shown(value, pattern, expected):
    assert format_decimal(value, pattern) == expected


@pytest.mark.parametrize(
    "value, pattern, expected",
    [
        (1.5, "0.0#", "1.5"),
        (1.0, "0.0#", "1.0"),
        (1.25, "0.0#", "1.25"),
        (1.001, "0.0#", "1.0"),
        (1.255, "0.0#", "1.26"),
        (2, "0.00##", "2.00"),
        (1.23456, "0.00##", "1.2346"),
        (1.2301, "0.00##", "1.2301"),
        (1.23, "0.00##", "1.23"),
        (1.203, "0.00##", "1.203"),
    ],
)
def test_s2_combined_required_and_optional(value, pattern, expected):
    assert format_decimal(value, pattern) == expected


def test_s2_combined_negative():
    assert format_decimal(-1.25, "0.0#") == "-1.25"
    assert format_decimal(-1.0, "0.0#") == "-1.0"
    assert format_decimal(-1.205, "0.0#") == "-1.2"


def test_s2_combined_with_grouping():
    assert format_decimal(1234567.0, "#,##0.0#") == "1,234,567.0"
    assert format_decimal(1234567.125, "#,##0.0#") == "1,234,567.12"


# ---------------- S3: floats ----------------

@pytest.mark.parametrize(
    "value, expected",
    [(0.05, "0.0"), (0.15, "0.2"), (0.25, "0.2"), (0.35, "0.4"), (0.45, "0.4"), (0.051, "0.1")],
)
def test_s3_float_ties_one_place(value, expected):
    assert format_decimal(value, "#,##0.0") == expected


@pytest.mark.parametrize(
    "value, expected",
    [(2.675, "2.68"), (1.015, "1.02"), (1.005, "1.00"), (0.125, "0.12"), (0.375, "0.38"), (123456789.125, "123456789.12")],
)
def test_s3_float_ties_two_places(value, expected):
    assert format_decimal(value, "0.00") == expected


@pytest.mark.parametrize(
    "value, expected",
    [(0.5, "0"), (1.5, "2"), (2.5, "2"), (3.5, "4"), (0.51, "1"), (-1.5, "-2"), (-2.5, "-2"), (-3.5, "-4")],
)
def test_s3_float_ties_no_places(value, expected):
    assert format_decimal(value, "0") == expected


def test_s3_negative_float_ties():
    assert format_decimal(-0.15, "0.0") == "-0.2"
    assert format_decimal(-0.25, "0.0") == "-0.2"
    assert format_decimal(-2.675, "0.00") == "-2.68"
    assert format_decimal(-1.015, "#,##0.0#") == "-1.02"


def test_s3_large_float_shortest_digits():
    assert format_decimal(1e23, "0") == "1" + "0" * 23
    assert format_decimal(1e23, "#,##0") == "100,000,000,000,000,000,000,000"
    assert format_decimal(-1e23, "0.#") == "-1" + "0" * 23
    assert format_decimal(1.5e20, "0.00") == "15" + "0" * 19 + ".00"


def test_s3_small_float_exponent_ties():
    assert format_decimal(5e-7, "0.000000") == "0.000000"
    assert format_decimal(1.5e-6, "0.000000") == "0.000002"
    assert format_decimal(2.5e-6, "0.000000") == "0.000002"
    assert format_decimal(3.5e-6, "0.000000") == "0.000004"
    assert format_decimal(1.5e-6, "0.######") == "0.000002"


def test_s3_float_many_places_no_binary_noise():
    assert format_decimal(0.1, "0." + "0" * 20) == "0.1" + "0" * 19
    assert format_decimal(0.1 + 0.2, "0." + "0" * 16) == "0.3" + "0" * 15
    assert format_decimal(0.1 + 0.2, "0." + "#" * 17) == "0.30000000000000004"
    assert format_decimal(1.23456789, "0.0000") == "1.2346"


def test_s3_repeated_calls_stable():
    first = [format_decimal(0.15, "0.0"), format_decimal(2.5, "0"), format_decimal(1.5, "0.#")]
    second = [format_decimal(0.15, "0.0"), format_decimal(2.5, "0"), format_decimal(1.5, "0.#")]
    assert first == second == ["0.2", "2", "1.5"]


# ---------------- S4: ints, Decimals, strings ----------------

def test_s4_numeric_strings():
    assert format_decimal("1.25", "0.0") == "1.2"
    assert format_decimal("1.35", "0.0") == "1.4"
    assert format_decimal("-1.25", "0.0") == "-1.2"
    assert format_decimal("0.05", "0.0") == "0.0"
    assert format_decimal("1.25", "0.#") == "1.2"
    assert format_decimal("-1.5", "0") == "-2"
    assert format_decimal("-2.5", "0") == "-2"


def test_s4_big_int_exact():
    assert format_decimal(12345678901234567890, "0") == "12345678901234567890"
    assert format_decimal(12345678901234567890, "#,##0") == "12,345,678,901,234,567,890"
    assert format_decimal(-12345678901234567890, "#,##0.##") == "-12,345,678,901,234,567,890"
    assert format_decimal(2**70, "0.00") == str(2**70) + ".00"


def test_s4_decimal_ties():
    assert format_decimal(Decimal("0.125"), "0.00") == "0.12"
    assert format_decimal(Decimal("2.675"), "0.00") == "2.68"
    assert format_decimal(Decimal("-0.125"), "0.00") == "-0.12"
    assert format_decimal(Decimal("2.5"), "0") == "2"
    assert format_decimal(Decimal("3.5"), "0") == "4"


def test_s4_decimal_exponent_forms():
    assert format_decimal(Decimal("1E+3"), "0") == "1000"
    assert format_decimal(Decimal("1.5E+1"), "0.#") == "15"
    assert format_decimal(Decimal("1.5E-6"), "0.000000") == "0.000002"


def test_s4_beyond_default_decimal_precision():
    ctx = decimal.getcontext().prec
    assert format_decimal(Decimal("123456789012345678901234567890.5"), "0") == "123456789012345678901234567890"
    assert format_decimal(Decimal("123456789012345678901234567891.5"), "0") == "123456789012345678901234567892"
    assert format_decimal("123456789012345678901234567890.125", "0.00") == "123456789012345678901234567890.12"
    assert decimal.getcontext().prec == ctx




def test_s4_near_ties_decided_by_all_digits():
    assert format_decimal("1.250000000000000000000000000000001", "0.0") == "1.3"
    assert format_decimal("0.1499999999999999999999", "0.0") == "0.1"
    assert format_decimal(Decimal("2.5000000000000000000000000000001"), "0") == "3"


def test_s4_int_with_decimal_patterns():
    assert format_decimal(7, "0.##") == "7"
    assert format_decimal(7, "0.0#") == "7.0"
    assert format_decimal(-7, "0.00") == "-7.00"


# ---------------- S5: grouping, padding, sign ----------------

def test_s5_grouping_with_rounding():
    assert format_decimal(1234567.891, "#,##0.00") == "1,234,567.89"
    assert format_decimal(999.995, "#,##0.00") == "1,000.00"
    assert format_decimal(999999.5, "#,##0") == "1,000,000"
    assert format_decimal(999.96, "#,##0.#") == "1,000"


def test_s5_indian_grouping():
    assert format_decimal(12345678, "#,##,##0") == "1,23,45,678"
    assert format_decimal(-12345678, "#,##,##0") == "-1,23,45,678"
    assert format_decimal(99999.5, "#,##,##0") == "1,00,000"
    assert format_decimal("1234567.25", "#,##,##0.0") == "12,34,567.2"


def test_s5_zero_padding():
    assert format_decimal(5, "000") == "005"
    assert format_decimal(5.5, "000.0") == "005.5"
    assert format_decimal(9.5, "00") == "10"
    assert format_decimal(99.5, "000") == "100"
    assert format_decimal(0.95, "00.0") == "01.0"
    assert format_decimal(1.0, "00.#") == "01"
    assert format_decimal("1.25", "000.0") == "001.2"


def test_s5_padding_with_grouping():
    assert format_decimal(5, "0,000") == "0,005"
    assert format_decimal(12345, "0,000") == "12,345"


def test_s5_minus_sign_on_nonzero():
    assert format_decimal(-1234567.5, "#,##0") == "-1,234,568"
    assert format_decimal(-1234.5, "#,##0.0") == "-1,234.5"
    assert format_decimal(Decimal("-1234.565"), "#,##0.00") == "-1,234.56"
    assert format_decimal(-0.15, "#,##0.#") == "-0.2"
