from unicode_rbnf.decimal_format import format_decimal


def test_s4_int_beyond_str_digit_limit():
    value = 10**5000
    assert format_decimal(value, "0") == "1" + "0" * 5000
