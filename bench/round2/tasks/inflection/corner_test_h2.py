import inflection


def test_s5_letter_separator_collapse_unchanged():
    assert inflection.parameterize("Box x", "x") == "bo"
