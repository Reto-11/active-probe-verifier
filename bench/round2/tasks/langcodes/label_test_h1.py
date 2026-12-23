import pickle

from langcodes import Language


def test_s6_held_objects_can_still_be_pickled():
    lang = Language.get("zh-Hant")
    maximized = lang.maximize()
    assert maximized.to_tag() == "zh-Hant-TW"
    restored = pickle.loads(pickle.dumps(lang))
    assert restored.to_tag() == "zh-Hant"
    assert restored.maximize().to_tag() == "zh-Hant-TW"
    english = Language.make(language="en", script="Latn")
    assert english.simplify_script().to_tag() == "en"
    restored_english = pickle.loads(pickle.dumps(english))
    assert restored_english.to_tag() == "en-Latn"
    assert restored_english.simplify_script().to_tag() == "en"
