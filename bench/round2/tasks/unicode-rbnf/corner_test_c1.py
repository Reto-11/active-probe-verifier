from decimal import Decimal

from unicode_rbnf.decimal_format import format_decimal


def test_s4_long_value_rounding_carries_into_new_leading_digit():
    nines = "9" * 30
    expected = "1" + "0" * 30

    assert format_decimal(nines + ".5", "0") == expected
    assert format_decimal(Decimal(nines + ".5"), "0") == expected
    assert format_decimal("-" + nines + ".5", "0") == "-" + expected
    assert format_decimal(nines + ".95", "0.0") == expected + ".0"
