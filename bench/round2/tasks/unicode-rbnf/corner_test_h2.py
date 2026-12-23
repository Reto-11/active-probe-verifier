from unicode_rbnf.decimal_format import format_decimal


def test_s3_large_float_beyond_28_digits():
    assert format_decimal(1e30, "0") == "1" + "0" * 30
