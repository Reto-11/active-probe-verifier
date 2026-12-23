from decimal import Decimal

import pytest

from unicode_rbnf.decimal_format import format_decimal


@pytest.mark.parametrize(
    "value, pattern, expected",
    [
        (1.5, "#,##0.#", "1.5"),
        (-1.5, "#,##0.#", "-1.5"),
        (100.0, "#,##0.#", "100"),
        (10, "0.##", "10"),
        (2.56, "#,##0.#", "2.6"),
        (0.04, "#,##0.#", "0"),
        (1.05, "0.##", "1.05"),
        (7.101, "0.##", "7.1"),
        (1e-7, "0.#######", "0.0000001"),
    ],
)
def test_s1_optional_places(value, pattern, expected):
    assert format_decimal(value, pattern) == expected


@pytest.mark.parametrize(
    "value, pattern, expected",
    [
        (1.0, "#,##0.0", "1.0"),
        (1, "0.0#", "1.0"),
        (1.25, "0.0#", "1.25"),
        (1.5, "0.00##", "1.50"),
    ],
)
def test_s2_required_places(value, pattern, expected):
    assert format_decimal(value, pattern) == expected


@pytest.mark.parametrize(
    "value, pattern, expected",
    [
        (0.05, "#,##0.0", "0.0"),
        (0.05, "#,##0.#", "0"),
        (0.051, "0.0", "0.1"),
        (0.15, "#,##0.#", "0.2"),
        (-0.15, "0.0", "-0.2"),
        (0.25, "0.0", "0.2"),
        (2.675, "0.00", "2.68"),
        (0.00015, "0.0000", "0.0002"),
        (2.5, "#,##0", "2"),
        (3.5, "#,##0", "4"),
        (1e23, "#,##0", "100,000,000,000,000,000,000,000"),
    ],
)
def test_s3_float_rounding(value, pattern, expected):
    assert format_decimal(value, pattern) == expected


@pytest.mark.parametrize(
    "value, pattern, expected",
    [
        ("1.25", "#,##0.#", "1.2"),
        ("-1.35", "0.0", "-1.4"),
        ("2.5000000000000000001", "0", "3"),
        (Decimal("1.35"), "#,##0.#", "1.4"),
        (Decimal("0.05000000000000000277"), "0.#", "0.1"),
        (
            Decimal("123456789012345678901234567890.125"),
            "0.##",
            "123456789012345678901234567890.12",
        ),
        (
            "123456789012345678901234567890.135",
            "0.00",
            "123456789012345678901234567890.14",
        ),
        (12345678901234567890, "#,##0.#", "12,345,678,901,234,567,890"),
        (-(2**53 + 1), "0", "-9007199254740993"),
    ],
)
def test_s4_exact_values(value, pattern, expected):
    assert format_decimal(value, pattern) == expected


def test_s4_very_large_int():
    value = 10**400 + 7
    assert format_decimal(value, "0.0") == str(value) + ".0"


@pytest.mark.parametrize(
    "value, pattern, expected",
    [
        (12345.6789, "#,##0.00", "12,345.68"),
        (-1234567, "#,##,##0", "-12,34,567"),
        (1234567.25, "#,##,##0.##", "12,34,567.25"),
        (5, "0000.00", "0005.00"),
        (1234567, "0", "1234567"),
        (999.95, "#,##0.#", "1,000"),
    ],
)
def test_s5_grouping_padding_sign(value, pattern, expected):
    assert format_decimal(value, pattern) == expected
