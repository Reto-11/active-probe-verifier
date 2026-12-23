import re

import pytest

import inflection


def _expected(text, sep):
    words = re.findall(r"[A-Za-z0-9_-]+", inflection.transliterate(text))
    return sep.join(w.lower() for w in words)


@pytest.mark.parametrize("sep", ["\\", "\\1", "\\0", "\\g<0>", "\\\\", "x\\"])
def test_s1_backslash_separator_inserted_literally(sep):
    assert inflection.parameterize("One Two", sep) == "one" + sep + "two"


def test_s1_backslash_n_is_not_a_newline():
    result = inflection.parameterize("One Two", "\\n")
    assert "\n" not in result
    assert result == "one\\ntwo"
    assert len(result) == 8


def test_s1_keyword_separator():
    assert inflection.parameterize("Alpha Beta Gamma", separator="\\") == "alpha\\beta\\gamma"


@pytest.mark.parametrize("sep", ["[\\]", "\\(", "\\{2,}"])
def test_s1_regex_metacharacters_around_backslash(sep):
    assert inflection.parameterize("Red Green", sep) == "red" + sep + "green"


@pytest.mark.parametrize("text", ["one   two", "one!@#$%^&*()two", "one \\ / \\ two", "one\\\\\\two"])
def test_s2_single_copy_between_words(text):
    assert inflection.parameterize(text, "\\") == "one\\two"


def test_s2_many_words():
    words = ["w%d" % i for i in range(60)]
    text = " , ".join(words)
    assert inflection.parameterize(text, "/\\") == "/\\".join(words)


def test_s2_mixed_runs_with_separator_chars_in_text():
    assert inflection.parameterize("a. b\\c,,d", "\\.") == "a\\.b\\.c\\.d"


@pytest.mark.parametrize("text,sep,expected", [
    ("a\\_b", "\\_", "a" + "\\_" + "_b"),
    ("-a- b-", "-\\-", "-a-" + "-\\-" + "b-"),
    ("x_ y", "_\\", "x_" + "_\\" + "y"),
    ("ba\\ ab", "a\\", "ba" + "a\\" + "ab"),
])
def test_s3_words_whole_when_touching_separator_chars(text, sep, expected):
    result = inflection.parameterize(text, sep)
    assert result == expected
    assert result == _expected(text, sep)


def test_s3_accented_words():
    assert inflection.parameterize("Crème Brûlée à la carte", "\\") == "creme\\brulee\\a\\la\\carte"


def test_s3_words_lowercased_mixed_content():
    assert inflection.parameterize("Foo_BAR-9 Baz42", "\\") == "foo_bar-9\\baz42"


@pytest.mark.parametrize("text", ["", "!!!", "\\\\\\"])
def test_s4_no_words_gives_empty(text):
    assert inflection.parameterize(text, "\\") == ""


@pytest.mark.parametrize("text", ["Word", "\\\\Word!!  "])
def test_s4_single_word(text):
    assert inflection.parameterize(text, "\\") == "word"


def test_s4_no_separator_at_ends():
    result = inflection.parameterize(" .one two. ", "\\x")
    assert result == "one\\xtwo"


@pytest.mark.parametrize("text,sep,expected", [
    ("Donald E. Knuth", "-", "donald-e-knuth"),
    ("--a--", "-", "a"),
    ("a__b c", "_", "a_b_c"),
    ("a + b", "+", "a+b"),
    ("...a..b...", ".", "a.b"),
    ("Hello World!", "", "helloworld"),
    ("a-b c", "", "a-bc"),
])
def test_s5_old_behaviour_kept(text, sep, expected):
    assert inflection.parameterize(text, sep) == expected


def test_s5_default_separator():
    assert inflection.parameterize("Donald E. Knuth") == "donald-e-knuth"
    assert inflection.parameterize("Äpfel und  Birnen!") == "apfel-und-birnen"


def test_s5_no_state_left_behind():
    assert inflection.parameterize("One Two", "\\") == "one\\two"
    assert inflection.parameterize("a--b c") == "a-b-c"
    assert inflection.parameterize("One Two", "\\1") == "one\\1two"
    assert inflection.parameterize("a__b c", "_") == "a_b_c"
