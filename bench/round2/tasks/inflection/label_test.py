import pytest

import inflection


@pytest.mark.parametrize("separator", [
    "\\",
    r"\1",
    r"\n",
    r"\g<name>",
    r"\g<0>",
    r"\\",
    r"\d",
    r"-\-",
    r"a\b",
])
def test_s1_separator_is_literal(separator):
    result = inflection.parameterize("One Two", separator)
    assert result == "one" + separator + "two"


@pytest.mark.parametrize("separator", ["\\", r"\1", r"\t"])
def test_s2_one_separator_between_each_pair(separator):
    result = inflection.parameterize("One, two & (three)   four", separator)
    assert result == separator.join(["one", "two", "three", "four"])


@pytest.mark.parametrize(("text", "separator", "words"), [
    ("Chapter 1", r"\1", ["chapter", "1"]),
    ("Top 10 of 1999", r"\1", ["top", "10", "of", "1999"]),
    ("One none two", r"\n", ["one", "none", "two"]),
    ("one -two", r"\-", ["one", "-two"]),
    ("one _two_ three", r"\_", ["one", "_two_", "three"]),
    ("One_Two Three-Four", "\\", ["one_two", "three-four"]),
    ("one - two", "\\", ["one", "-", "two"]),
    ("Caf\u00e9 Ol\u00e9", "\\", ["cafe", "ole"]),
])
def test_s3_words_come_through_whole(text, separator, words):
    assert inflection.parameterize(text, separator) == separator.join(words)


def test_s3_backslashes_in_text_are_unwanted_characters():
    text = "\\One\\\\Two\\"
    assert inflection.parameterize(text, r"\1") == r"one\1two"


@pytest.mark.parametrize("separator", ["\\", r"\1", r"\g<name>"])
def test_s4_no_separator_at_the_ends(separator):
    result = inflection.parameterize("!One Two!", separator)
    assert result == "one" + separator + "two"


@pytest.mark.parametrize(("text", "expected"), [
    ("One", "one"),
    ("?!", ""),
    ("", ""),
])
def test_s4_single_word_or_no_words(text, expected):
    assert inflection.parameterize(text, "\\") == expected


@pytest.mark.parametrize(("text", "expected"), [
    ("Donald E. Knuth", "donald-e-knuth"),
    ("one - two", "one-two"),
    ("--One two--", "one-two"),
    ("__one__ two", "__one__-two"),
])
def test_s5_default_separator_unchanged(text, expected):
    assert inflection.parameterize(text) == expected


@pytest.mark.parametrize(("text", "separator", "expected"), [
    ("One _ two!", "_", "one_two"),
    ("Some *(bad)* text", "+", "some+bad+text"),
    ("One. Two.", ".", "one.two"),
    ("$One two$", "$", "one$two"),
])
def test_s5_single_character_separator_unchanged(text, separator, expected):
    assert inflection.parameterize(text, separator) == expected


@pytest.mark.parametrize(("text", "expected"), [
    ("One Two!", "onetwo"),
    ("one - two", "one-two"),
])
def test_s5_empty_separator_unchanged(text, expected):
    assert inflection.parameterize(text, "") == expected
