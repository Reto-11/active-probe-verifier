# parameterize() fails or gives garbled output when the separator contains a backslash

I use `inflection.parameterize` to build keys, and some of them need a separator with a backslash in it. Depending on the separator, I get an exception or something other than what I asked for:

```python
>>> import inflection
>>> inflection.parameterize("One Two", "\\")      # a single backslash
# raises an exception
>>> inflection.parameterize("One Two", r"\1")
# raises an exception
>>> inflection.parameterize("One Two", r"\n")     # backslash + letter n
'one\ntwo'                                        # contains a real newline
```

I expected `one\two`, `one\1two` and `one\ntwo` (backslash followed by `n`) when printed.

## Expected behaviour

A separator containing a backslash is just text, whatever characters surround the backslash. No sequence in it has a special meaning.

The words of the text are its runs of ASCII letters, digits, hyphens and underscores, after the usual conversion of accented characters. With a separator containing a backslash, the result should be exactly those words, lowercased, in order, with one copy of the separator between each neighbouring pair. That holds for any text: every word comes through whole, with no characters lost or added, whatever it begins or ends with. A backslash in the text itself is an unwanted character like any other punctuation.

There should be no separator at the start or end of the result, text with a single word gives just that word, and text with no words gives an empty string.

The default separator, other single-character separators without a backslash (`_`, `+`, `.` and so on) and the empty separator must give the same results as they do today, including how they collapse repeats and trim the ends.

## Not part of this report

The whole result is lowercased today, and I'm not asking for a decision on separators with capital letters. I'm also not asking for anything about separators of several characters that contain no backslash.
