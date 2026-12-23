import pytest

from langcodes import Language
from langcodes.tag_parser import LanguageTagError


def test_s5_ligature_tag_still_raises_after_lookalike_tag():
    Language.get("fi")
    with pytest.raises(LanguageTagError):
        Language.get("\ufb01")
