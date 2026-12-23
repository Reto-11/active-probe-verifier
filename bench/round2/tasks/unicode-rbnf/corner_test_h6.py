from decimal import Decimal

from unicode_rbnf.decimal_format import format_decimal


def test_s4_decimal_beyond_default_exponent_limit():
    assert format_decimal(Decimal("1E+1000000"), "0") == "1" + "0" * 1000000
