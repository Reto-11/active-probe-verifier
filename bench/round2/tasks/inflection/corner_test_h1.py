import inflection


def test_s5_letter_separator_unchanged():
    assert inflection.parameterize("Box X", "x") == "box"
