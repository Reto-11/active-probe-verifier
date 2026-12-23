from unicode_rbnf.decimal_format import format_decimal


def test_optional_fraction_digit_is_kept():
    assert format_decimal(1.5, "#,##0.#") == "1.5"
    assert format_decimal(1.0, "#,##0.#") == "1"


def test_float_tie_rounds_to_even():
    assert format_decimal(0.05, "#,##0.0") == "0.0"
