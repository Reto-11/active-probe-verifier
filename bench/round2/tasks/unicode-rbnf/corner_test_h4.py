import decimal

from unicode_rbnf.decimal_format import format_decimal


def test_s3_ties_to_even_regardless_of_caller_context():
    with decimal.localcontext() as ctx:
        ctx.rounding = decimal.ROUND_HALF_UP
        assert format_decimal(0.25, "0.0") == "0.2"
        assert format_decimal(2.5, "0") == "2"
