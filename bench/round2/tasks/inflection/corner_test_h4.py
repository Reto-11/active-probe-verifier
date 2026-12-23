import inflection


def test_s5_single_letter_separator_collapse_unchanged():
    assert inflection.parameterize("TAX FREE", "x") == "taxxfree"
