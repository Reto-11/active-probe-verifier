import inflection


def test_s5_single_letter_separator_trim_unchanged():
    assert inflection.parameterize("Xbox one", "x") == "boxone"
