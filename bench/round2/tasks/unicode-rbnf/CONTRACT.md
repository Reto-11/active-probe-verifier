# Contract: unicode-rbnf

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. Optional '#' decimal places are shown only as far as the last non-zero decimal of the rounded value, and the decimal point is dropped when no decimals remain.
- S2. Required '0' decimal places are always shown, including in patterns that combine '0' and '#' places.
- S3. Floats are rounded by the shortest decimal Python prints for them, to nearest with ties to even, for any number of places including none and for either sign.
- S4. Ints, Decimals and numeric strings are accepted and taken at exactly the value they spell out, at any size, with the same rounding and no other loss of digits.
- S5. Grouping, zero padding of the integer part of non-negative numbers, and the minus sign on non-zero results work as before, applied to the rounded value.

Left open (no label may depend on these):
- O1. Whether a negative value that rounds to zero keeps its minus sign.
- O2. What is returned or raised for infinities and NaN.
- O3. What happens with strings that are not plain numbers, or that have surrounding whitespace.
- O4. Whether a zero integer part is shown when the integer pattern has no '0', as in '#.##'.
- O5. Whether the minus sign counts towards the width when negative numbers are zero padded.
