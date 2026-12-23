from unicode_rbnf.decimal_format import format_decimal


def test_s4_huge_numeric_string_kept_exactly():
    value = "1" + "0" * 1000000 + "7"
    assert format_decimal(value, "0") == value
