from unicode_rbnf.decimal_format import format_decimal


def test_s4_more_than_a_million_digits():
    value = "1" + "0" * 1_000_001
    assert format_decimal(value, "0") == value
