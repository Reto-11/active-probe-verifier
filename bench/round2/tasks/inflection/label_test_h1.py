import inflection


def test_s1_separator_with_spaces_around_backslash_is_literal():
    separator = " \\ "
    assert inflection.parameterize("One Two", separator) == "one" + separator + "two"
