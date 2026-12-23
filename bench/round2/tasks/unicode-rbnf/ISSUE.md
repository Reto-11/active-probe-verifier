# format_decimal loses optional decimals and rounds some numbers wrongly

I use `format_decimal` from `unicode_rbnf.decimal_format` to print numbers with ICU-style patterns, and several results are wrong.

```python
from unicode_rbnf.decimal_format import format_decimal

format_decimal(1.5, "#,##0.#")   # '1', expected '1.5'
format_decimal(0.05, "#,##0.0")  # '0.1', expected '0.0'
format_decimal(0.15, "#,##0.0")  # '0.1', expected '0.2'
format_decimal("1.25", "0.0")    # ValueError, expected '1.2'
format_decimal(12345678901234567890, "0")  # last digits change
```

## Expected behaviour

The number of places after the point in the pattern is the maximum number of decimals. The value is rounded to that many places, and then:

- A `0` place is always shown, even when its digit is zero. A `#` place is shown only when it is needed to reach the last non-zero decimal of the rounded value. The two can be combined, as in `0.0#`.
- If no decimals are left to show, the decimal point is not shown either, so `1.0` with `#,##0.#` is `1`.

Rounding is to the nearest value, and exact ties go to the even digit. This holds for every pattern, including those with no decimals at all, and for negative numbers as well as positive ones.

What counts as a tie is decided by the number as the user sees it. A float stands for the shortest decimal that Python prints for it, so `0.05` is exactly five hundredths and `1e23` is a one followed by 23 zeros. Ints, `Decimal` values and numeric strings such as `"1.25"` are all accepted, and stand for exactly the value they spell out, however many digits they have. No digit may be lost or altered except by the rounding the pattern asks for.

Grouping (including Indian-style `#,##,##0`), zero padding of the integer part of non-negative numbers, and the minus sign on non-zero results should keep working as they do now, applied to the rounded value.
