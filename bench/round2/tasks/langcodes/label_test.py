import gc
import itertools
import string
import tracemalloc

import pytest

from langcodes import Language, standardize_tag, tag_is_valid
from langcodes.tag_parser import LanguageTagError

MAX_OBJECTS = 5_000
MAX_BYTES = 3_000_000
MANY = 8_000


def live_languages():
    gc.collect()
    return sum(1 for obj in gc.get_objects() if type(obj) is Language)


def letters(n):
    abc = string.ascii_lowercase
    return abc[n // 676 % 26] + abc[n // 26 % 26] + abc[n % 26]


def flood(prefix="en", count=MANY):
    for n in range(count):
        Language.get(f"{prefix}-{n:06x}")


def spellings(count):
    base = "en-latn-us-oxendict"
    positions = [i for i, char in enumerate(base) if char.isalpha()]
    for n in range(count):
        chars = list(base)
        for bit, position in enumerate(positions):
            if n >> bit & 1:
                chars[position] = chars[position].upper()
        yield "".join(chars)


TAG_FORMS = {
    "variant": lambda n: f"en-{n:06x}",
    "script": lambda n: f"en-q{letters(n)}",
    "territory": lambda n: f"q{letters(n // 1000)[1:]}-{n % 1000:03d}",
    "extension": lambda n: f"en-u-{n:06x}",
    "private": lambda n: f"en-x-{n:06x}",
    "replaced_language": lambda n: f"iw-{n:06x}",
}


@pytest.mark.parametrize("normalize", [True, False])
@pytest.mark.parametrize("form", sorted(TAG_FORMS))
def test_s1_parsed_tags_are_not_all_kept(form, normalize):
    make_tag = TAG_FORMS[form]
    for n in range(MANY):
        Language.get(make_tag(n), normalize=normalize)
    assert live_languages() <= MAX_OBJECTS


@pytest.mark.parametrize("helper", [tag_is_valid, standardize_tag])
def test_s1_helpers_do_not_keep_everything(helper):
    for n in range(MANY):
        helper(f"de-Latn-{n:06x}")
    assert live_languages() <= MAX_OBJECTS


def test_s1_mixed_normalize_options():
    for n in range(MANY):
        Language.get(f"it-{n:06x}", normalize=True)
        Language.get(f"it-{n:06x}", normalize=False)
    assert live_languages() <= MAX_OBJECTS


BUILDERS = {
    "make_variants": lambda n: Language.make(language="fr", variants=[f"{n:06x}"]),
    "make_extensions": lambda n: Language.make(
        language="fr", extensions=[f"u-{n:06x}"]
    ),
    "make_private": lambda n: Language.make(private=f"x-{n:06x}"),
    "get_from_made_object": lambda n: Language.get(
        Language.make(language="nl", variants=[f"{n:06x}"])
    ),
    "update": lambda n: Language.get("es").update(
        Language.make(variants=[f"{n:06x}"])
    ),
    "update_dict": lambda n: Language.get("es").update_dict(
        {"private": f"x-{n:06x}"}
    ),
    "maximize": lambda n: Language.get(f"pt-{n:06x}").maximize(),
    "simplify_script": lambda n: Language.make(
        language="en", script="Latn", variants=[f"{n:06x}"]
    ).simplify_script(),
    "prefer_macrolanguage": lambda n: Language.get(
        f"arb-{n:06x}"
    ).prefer_macrolanguage(),
    "broaden": lambda n: Language.get(f"sv-{n:06x}").broaden(),
}


@pytest.mark.parametrize("name", sorted(BUILDERS))
def test_s2_built_and_derived_objects_are_not_all_kept(name):
    build = BUILDERS[name]
    for n in range(MANY):
        build(n)
    assert live_languages() <= MAX_OBJECTS


@pytest.mark.parametrize("normalize", [True, False])
def test_s3_spellings_of_one_tag_level_off(normalize):
    Language.get("en-Latn-US-oxendict", normalize=normalize)
    gc.collect()
    tracemalloc.start()
    try:
        before = tracemalloc.get_traced_memory()[0]
        for tag in spellings(40_000):
            Language.get(tag, normalize=normalize)
        gc.collect()
        retained = tracemalloc.get_traced_memory()[0] - before
    finally:
        tracemalloc.stop()
    assert retained <= MAX_BYTES


@pytest.mark.parametrize("normalize", [True, False])
def test_s4_get_twice_in_a_row_is_same_object(normalize):
    for n in range(MANY):
        tag = f"da-{n:06x}"
        first = Language.get(tag, normalize=normalize)
        second = Language.get(tag, normalize=normalize)
        assert first is second, tag


def test_s4_make_twice_in_a_row_is_same_object():
    for n in range(MANY):
        first = Language.make(language="da", private=f"x-{n:06x}")
        second = Language.make(language="da", private=f"x-{n:06x}")
        assert first is second, n


@pytest.mark.parametrize("tag", ["en-US", "iw", "sh-QU", "zh-min-nan", "und"])
def test_s4_common_tags_twice_in_a_row_after_many_others(tag):
    Language.get(tag)
    flood("fi")
    first = Language.get(tag)
    second = Language.get(tag)
    assert first is second


def test_s5_results_unchanged_after_many_tags():
    expected = {
        ("en_us", True): "en-US",
        ("iw", True): "he",
        ("iw", False): "iw",
        ("sgn-US", True): "ase",
        ("sgn-US", False): "sgn-US",
        ("sh-QU", True): "sr-Latn-EU",
        ("en-gb-oed", True): "en-GB-oxendict",
        ("en-gb-oed", False): "en-gb-oed",
        ("zh-min", True): "nan-x-zh-min",
        ("und", True): "und",
    }
    for prefix in ("nb", "pl"):
        for (tag, normalize), result in expected.items():
            assert Language.get(tag, normalize=normalize).to_tag() == result
        flood(prefix)
    for (tag, normalize), result in expected.items():
        assert Language.get(tag, normalize=normalize).to_tag() == result


def test_s5_every_tag_in_a_long_run_is_parsed_correctly():
    for n in range(MANY):
        lang = Language.get(f"iw-{n:06x}")
        assert lang.language == "he"
        assert lang.variants == [f"{n:06x}"]
        raw = Language.get(f"iw-{n:06x}", normalize=False)
        assert raw.language == "iw"
        assert raw.variants == [f"{n:06x}"]


def test_s5_helpers_unchanged_after_many_tags():
    flood("cs")
    assert tag_is_valid("ja") is True
    assert tag_is_valid("jp") is False
    assert tag_is_valid("spa-MX-Latn") is False
    assert tag_is_valid("en-000000") is False
    assert standardize_tag("zh-cmn-hans-cn") == "zh-Hans-CN"
    assert standardize_tag("arb-Arab", macro=True) == "ar"


@pytest.mark.parametrize("tag", ["spa-mx-latn", "", "C.UTF-8"])
def test_s5_malformed_tags_still_raise(tag):
    flood("hu")
    for _ in range(2):
        with pytest.raises(LanguageTagError):
            Language.get(tag)


def test_s6_held_objects_keep_their_values():
    held = [Language.get(f"tr-{n:06x}") for n in range(MANY)]
    flood("ro")
    for n, lang in enumerate(held):
        assert lang.to_tag() == f"tr-{n:06x}"
        assert lang.language == "tr"
        assert lang.variants == [f"{n:06x}"]


def test_s6_held_objects_keep_working():
    traditional = Language.get("zh-Hant")
    english = Language.make(language="en", script="Latn")
    arabic = Language.get("arb-Arab")
    maximized = Language.get("ja").maximize()
    flood("uk")
    assert traditional.maximize().to_tag() == "zh-Hant-TW"
    assert english.simplify_script().to_tag() == "en"
    assert arabic.broader_tags() == [
        "arb-Arab", "ar-Arab", "arb", "ar", "und-Arab", "und",
    ]
    assert maximized.to_tag() == "ja-Jpan-JP"
    updated = traditional.update(Language.make(territory="HK"))
    assert updated.to_tag() == "zh-Hant-HK"
