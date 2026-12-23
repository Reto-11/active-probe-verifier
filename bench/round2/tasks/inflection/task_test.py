import pytest

import inflection


@pytest.mark.parametrize("separator", ["\\", r"\1"])
def test_parameterize_with_backslash_separator(separator):
    assert inflection.parameterize("One Two", separator) == "one" + separator + "two"
