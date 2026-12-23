# Contract: inflection

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. A separator containing a backslash is inserted literally, whatever characters surround the backslash; it never raises and no sequence in it has a special meaning.
- S2. With such a separator, exactly one copy appears between each neighbouring pair of words, however many words there are and whatever run of unwanted characters divided them.
- S3. With such a separator, every word (a run of ASCII letters, digits, hyphens and underscores after accent conversion) comes through whole and lowercased, whatever it begins or ends with; backslashes in the text are unwanted characters.
- S4. With such a separator, the result has no separator at either end; a single word gives just that word, and text without words gives an empty string.
- S5. The default separator, other single-character separators without a backslash, and the empty separator give the same results as before, including collapsing repeats and trimming ends.

Left open (no label may depend on these):
- O1. Whether capital letters in a separator are preserved or lowercased with the rest of the result.
- O2. How separators of several characters without a backslash collapse or trim when the text itself contains some of their characters.
- O3. What happens when the separator is not a str, such as None or bytes.
- O4. Whether the documentation should describe which separators are supported.
