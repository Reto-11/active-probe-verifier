from unicode_rbnf.decimal_format import format_decimal


def test_s4_int_longer_than_str_conversion_limit():
    value = 10**5000 + 7
    assert format_decimal(value, "0") == "1" + "0" * 4999 + "7"
