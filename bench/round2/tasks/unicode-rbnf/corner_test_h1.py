from unicode_rbnf.decimal_format import format_decimal


def test_s4_big_value_rounding_carries_into_new_digit():
    assert format_decimal("9" * 30 + ".7", "0") == "1" + "0" * 30
