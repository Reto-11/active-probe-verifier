import random
import re
import unicodedata

import pytest

import inflection
from inflection import parameterize


def _words(text):
    return re.findall(r"[A-Za-z0-9\-_]+", inflection.transliterate(text))


def expected(text, sep):
    return sep.join(w.lower() for w in _words(text))


def old_parameterize(string, separator="-"):
    string = inflection.transliterate(string)
    string = re.sub(r"(?i)[^a-z0-9\-_]+", lambda m: separator, string)
    if separator:
        re_sep = re.escape(separator)
        string = re.sub(r"%s{2,}" % re_sep, lambda m: separator, string)
        string = re.sub(r"(?i)^{sep}|{sep}$".format(sep=re_sep), "", string)
    return string.lower()


BACKSLASH_SEPS = [
    "\\",
    "\\\\",
    "\\\\\\",
    r"\1",
    r"\n",
    r"\t",
    r"\g<0>",
    r"\g<1>",
    r"\x41",
    r"\d+",
    r"\\n",
    r"a\b",
    r"\b",
    r"\w",
    r"\s",
    r"\ ",
    r" \ ",
    r"\-",
    r"-\-",
    r"_\_",
    r"\.",
    r"\.*",
    r"\a",
    r"x\y",
    r"\0",
    r"\9",
    r"\u0041",
    r"\N{DASH}",
    r"(\1)",
    r"[\]",
    "/\\",
    "\\/",
    "\\\n",
    "\\\t",
    "|\\|",
    r"\Z",
    r"\A",
]


# ---------- reported cases ----------

def test_single_backslash():
    assert parameterize("One Two", "\\") == "one\\two"


def test_backslash_digit():
    assert parameterize("One Two", r"\1") == "one\\1two"


def test_backslash_n_is_literal():
    result = parameterize("One Two", r"\n")
    assert result == "one\\ntwo"
    assert "\n" not in result


def test_existing_test_shape():
    for sep in ["\\", r"\1"]:
        assert parameterize("One Two", sep) == "one" + sep + "two"


@pytest.mark.parametrize("sep", BACKSLASH_SEPS)
def test_two_words_all_seps(sep):
    assert parameterize("One Two", sep) == "one" + sep + "two"


@pytest.mark.parametrize("sep", BACKSLASH_SEPS)
def test_many_words_all_seps(sep):
    text = "Donald E. Knuth, the Art of Programming"
    assert parameterize(text, sep) == expected(text, sep)


@pytest.mark.parametrize("sep", BACKSLASH_SEPS)
def test_no_leading_trailing_sep(sep):
    result = parameterize("  !!Hello, World!!  ", sep)
    assert result == "hello" + sep + "world"


@pytest.mark.parametrize("sep", BACKSLASH_SEPS)
def test_single_word(sep):
    assert parameterize("Hello", sep) == "hello"
    assert parameterize("  ...Hello???  ", sep) == "hello"


@pytest.mark.parametrize("sep", BACKSLASH_SEPS)
def test_no_words_gives_empty(sep):
    assert parameterize("", sep) == ""
    assert parameterize("   ", sep) == ""
    assert parameterize("!!! ??? ...", sep) == ""
    assert parameterize("\\", sep) == ""
    assert parameterize("\\\\ \\", sep) == ""


@pytest.mark.parametrize("sep", BACKSLASH_SEPS)
def test_runs_of_unwanted_chars_single_sep(sep):
    assert parameterize("a   b!!!c\t\td\n\ne", sep) == sep.join("abcde")


@pytest.mark.parametrize("sep", [r"\1", "\\", r"\n", r"\\", r"\g<0>"])
def test_backslash_in_text_is_punctuation(sep):
    assert parameterize("a\\b", sep) == "a" + sep + "b"
    assert parameterize("\\a\\", sep) == "a"
    assert parameterize("a\\\\\\b", sep) == "a" + sep + "b"
    assert parameterize(r"C:\Users\Bob", sep) == expected(r"C:\Users\Bob", sep)
    assert parameterize(r"one\1two", sep) == expected(r"one\1two", sep)


@pytest.mark.parametrize("sep", ["\\", r"\1", r"\n", r"\-", r"-\-", r"_\_"])
def test_words_beginning_or_ending_with_hyphen_underscore(sep):
    for text in ["-a b-", "_a_ _b_", "--a-- __b__", "- a -", "_ _", "-", "_",
                 "-a", "a-", "--", "__", "a - b", "a _ b", "-- --"]:
        assert parameterize(text, sep) == expected(text, sep), text


@pytest.mark.parametrize("sep", ["\\", r"\1", r"\n", r"a\b", r"\-"])
def test_words_containing_hyphen_underscore_inside(sep):
    text = "snake_case kebab-case Mixed_Up-Words"
    assert parameterize(text, sep) == expected(text, sep)
    assert parameterize(text, sep) == (
        "snake_case" + sep + "kebab-case" + sep + "mixed_up-words"
    )


@pytest.mark.parametrize("sep", ["\\", r"\1", r"\n", r"\a", r"x\y"])
def test_word_equal_to_separator_pieces(sep):
    # words that look like parts of the separator must survive whole
    text = "n 1 a x y n1 nn aa"
    assert parameterize(text, sep) == expected(text, sep)
    text = "1 1 1"
    assert parameterize(text, sep) == sep.join(["1", "1", "1"])
    text = "n n n"
    assert parameterize(text, sep) == sep.join(["n", "n", "n"])


def test_separator_repeated_as_words_not_collapsed():
    sep = r"\n"
    assert parameterize("n n", sep) == "n" + sep + "n"
    sep = "\\"
    assert parameterize("a b c", sep) == "a\\b\\c"


def test_digits_and_case():
    assert parameterize("ABC 123 DeF", "\\") == "abc\\123\\def"
    assert parameterize("2024 Report Q1", r"\1") == "2024\\1report\\1q1"


@pytest.mark.parametrize("sep", ["\\", r"\1", r"\n"])
def test_accented_characters(sep):
    assert parameterize("Café Münch", sep) == "cafe" + sep + "munch"
    assert parameterize("Éric Ñandú", sep) == "eric" + sep + "nandu"
    assert parameterize("Crème brûlée", sep) == "creme" + sep + "brulee"


@pytest.mark.parametrize("sep", ["\\", r"\1", r"\n"])
def test_non_ascii_junk_and_unicode(sep):
    for text in ["日本語 text", "naïve — dash", "emoji 😀 here", "a\u00a0b",
                 "ǅ x", "ﬁne print", "x²", "über\\straße"]:
        assert parameterize(text, sep) == expected(text, sep), text


def test_result_is_str_and_lowercase():
    r = parameterize("ABC DEF", "\\")
    assert isinstance(r, str)
    assert r == r.lower()


def test_no_exception_for_any_backslash_sep_with_odd_text():
    for sep in BACKSLASH_SEPS:
        for text in ["", "a", "a b", "\\", "\\1", "a\\1b", "\n", "a\nb", "%s", "{sep}",
                     "(a) [b] {c}", "a.b*c+d?e"]:
            assert parameterize(text, sep) == expected(text, sep)


# ---------- larger inputs ----------

def test_large_input_many_words():
    n = 5000
    ws = ["w%d" % i for i in range(n)]
    text = " , ".join(ws)
    for sep in ["\\", r"\1", r"\n"]:
        assert parameterize(text, sep) == sep.join(ws)


def test_large_input_long_runs_of_punctuation():
    text = "a" + "!" * 20000 + "b" + " " * 20000 + "c"
    for sep in ["\\", r"\1"]:
        assert parameterize(text, sep) == sep.join("abc")


def test_long_word():
    w = "x" * 50000
    assert parameterize("  " + w + "  ", "\\") == w
    assert parameterize(w + " " + w, r"\n") == w + r"\n" + w


def test_random_texts_against_model():
    rng = random.Random(12345)
    alphabet = list("abcXYZ019-_ .,!?\\/\t\n:;'\"()éüñ") + ["\\n", "\\1", "--", "__"]
    seps = BACKSLASH_SEPS + ["\\" + c for c in "abn1_-."]
    for _ in range(300):
        text = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 40)))
        sep = rng.choice(seps)
        assert parameterize(text, sep) == expected(text, sep), (text, sep)


def test_random_texts_edge_heavy():
    rng = random.Random(777)
    alphabet = ["-", "_", " ", "a", "1", "n", "\\"]
    for _ in range(300):
        text = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 14)))
        for sep in ["\\", r"\1", r"\n", r"\-", r"_\_"]:
            assert parameterize(text, sep) == expected(text, sep), (text, sep)


# ---------- unchanged behaviour ----------

def test_default_examples():
    assert parameterize("Donald E. Knuth") == "donald-e-knuth"
    assert parameterize("Hello, World!") == "hello-world"
    assert parameterize("  Leading and trailing  ") == "leading-and-trailing"
    assert parameterize("") == ""
    assert parameterize("Café au lait") == "cafe-au-lait"


def test_documented_other_separators():
    assert parameterize("Donald E. Knuth", "_") == "donald_e_knuth"
    assert parameterize("Donald E. Knuth", "+") == "donald+e+knuth"
    assert parameterize("Donald E. Knuth", ".") == "donald.e.knuth"
    assert parameterize("Donald E. Knuth", "") == "donaldeknuth"


UNCHANGED_TEXTS = [
    "",
    "One Two",
    "Donald E. Knuth",
    "  lead and trail  ",
    "a--b",
    "a__b",
    "-a-",
    "_a_",
    "--a--",
    "a - b",
    "a _ b",
    "a...b",
    "a+b",
    "a++b",
    "!!!",
    "Café Münch",
    "snake_case kebab-case",
    "a  b   c",
    "x.y.z",
    "10 + 20 = 30",
    "C:\\path\\file",
    "a\\b",
    "tab\tsep\nnl",
    "---",
    "___",
]

UNCHANGED_SEPS = ["-", "_", "+", ".", "", " ", "/", "|", "*", "~", "#", ",", ":", "x", "1"]


@pytest.mark.parametrize("sep", UNCHANGED_SEPS)
def test_non_backslash_separators_match_previous_behaviour(sep):
    for text in UNCHANGED_TEXTS:
        assert parameterize(text, sep) == old_parameterize(text, sep), (text, sep)


def test_default_matches_previous_behaviour():
    for text in UNCHANGED_TEXTS:
        assert parameterize(text) == old_parameterize(text), text


def test_collapse_and_trim_still_for_hyphen():
    assert parameterize("a - b") == old_parameterize("a - b")
    assert parameterize("--a--") == old_parameterize("--a--")
    assert parameterize("a   b") == "a-b"
    assert parameterize("  a  ") == "a"


def test_underscore_sep_collapses_and_trims():
    assert parameterize("__a__b__", "_") == old_parameterize("__a__b__", "_")
    assert parameterize(" a  b ", "_") == "a_b"


def test_empty_separator_drops_unwanted():
    assert parameterize("a b, c!", "") == "abc"
    assert parameterize("Café Münch", "") == "cafemunch"


def test_random_non_backslash_matches_previous():
    rng = random.Random(99)
    alphabet = list("abcXYZ019-_ .,!?/\t\n+:éü")
    seps = ["-", "_", "+", ".", "", " ", "/", ":", "*", "|"]
    for _ in range(300):
        text = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 30)))
        sep = rng.choice(seps)
        assert parameterize(text, sep) == old_parameterize(text, sep), (text, sep)


def test_other_functions_untouched():
    assert inflection.underscore("DeviceType") == "device_type"
    assert inflection.dasherize("device_type") == "device-type"
    assert inflection.transliterate("Café") == "Cafe"
