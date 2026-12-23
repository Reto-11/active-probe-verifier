import gc
import tracemalloc

import pytest

from langcodes import Language, LanguageTagError, standardize_tag, tag_is_valid

MAX_LANGUAGES = 5000


def count_languages():
    gc.collect()
    return sum(1 for o in gc.get_objects() if type(o) is Language)


def letters(n, width):
    chars = []
    for _ in range(width):
        n, r = divmod(n, 26)
        chars.append(chr(97 + r))
    return "".join(reversed(chars))


def spellings(count, base="en-latn-us-oxendict"):
    positions = [i for i, char in enumerate(base) if char.isalpha()]
    for n in range(count):
        chars = list(base)
        for bit, position in enumerate(positions):
            if n >> bit & 1:
                chars[position] = chars[position].upper()
        yield "".join(chars)


@pytest.fixture(autouse=True)
def _collect():
    gc.collect()
    yield
    gc.collect()


def churn_get(count, normalize=True):
    for n in range(count):
        Language.get(f"en-{n:06x}", normalize=normalize)


def churn_mixed(count):
    for n in range(count):
        Language.get(f"{letters(n, 3)}-Latn-{letters(n // 7, 2).upper()}")


# ---------------------------------------------------------------- bounds


def test_reported_case_tag_is_valid_bounded():
    for n in range(60_000):
        assert tag_is_valid(f"en-{n:06x}") is False
    assert count_languages() <= MAX_LANGUAGES


def test_get_normalize_true_bounded():
    churn_get(25_000, True)
    assert count_languages() <= MAX_LANGUAGES


def test_get_normalize_false_bounded():
    churn_get(25_000, False)
    assert count_languages() <= MAX_LANGUAGES


def test_get_varied_languages_and_territories_bounded():
    churn_mixed(25_000)
    assert count_languages() <= MAX_LANGUAGES


def test_get_varied_languages_unnormalized_bounded():
    for n in range(20_000):
        Language.get(f"{letters(n, 3)}-{letters(n // 3, 4).title()}", normalize=False)
    assert count_languages() <= MAX_LANGUAGES


def test_private_use_tags_bounded():
    for n in range(20_000):
        Language.get(f"en-x-{n:x}")
        Language.get(f"fr-FR-x-{n:x}", normalize=False)
    assert count_languages() <= MAX_LANGUAGES


def test_extension_tags_bounded():
    for n in range(20_000):
        Language.get(f"en-u-{n:08x}")
    assert count_languages() <= MAX_LANGUAGES


def test_standardize_tag_bounded():
    for n in range(25_000):
        standardize_tag(f"en-{n:06x}")
        standardize_tag(f"de_de_{n:06x}", macro=True)
    assert count_languages() <= MAX_LANGUAGES


def test_make_bounded():
    for n in range(25_000):
        Language.make(language="en", variants=[f"{n:06x}"])
    assert count_languages() <= MAX_LANGUAGES


def test_make_varied_fields_bounded():
    for n in range(20_000):
        Language.make(
            language=letters(n, 3),
            script="Latn",
            territory="US",
            extlangs=[letters(n // 5, 3)],
            private=f"x-{n:x}",
        )
    assert count_languages() <= MAX_LANGUAGES


def test_update_bounded():
    other = Language.get("fr-CA")
    for n in range(15_000):
        base = Language.make(language="en", variants=[f"{n:06x}"])
        base.update(other)
        base.update_dict({"territory": "GB"})
    del base
    assert count_languages() <= MAX_LANGUAGES


def test_derived_methods_bounded():
    for n in range(8_000):
        lang = Language.get(f"en-Latn-{n:06x}")
        lang.maximize()
        lang.simplify_script()
        lang.broaden()
        lang.update(Language.get("fr"))
        lang2 = Language.get(f"{letters(n, 3)}-Latn-US-{n:06x}")
        lang2.maximize()
        lang2.broaden()
    del lang, lang2
    assert count_languages() <= MAX_LANGUAGES


def test_broaden_and_simplify_bounded():
    for n in range(10_000):
        lang = Language.get(f"yi-Hebr-{n:06x}")
        lang.simplify_script()
        lang.broaden()
    del lang
    assert count_languages() <= MAX_LANGUAGES


def test_bounded_after_two_rounds():
    churn_get(15_000)
    first = count_languages()
    churn_get(15_000)
    for n in range(15_000, 30_000):
        tag_is_valid(f"en-{n:06x}")
    second = count_languages()
    assert first <= MAX_LANGUAGES
    assert second <= MAX_LANGUAGES


def test_released_held_objects_are_freed():
    held = [Language.get(f"en-{n:06x}") for n in range(12_000)]
    assert held[0].to_tag() == "en-000000"
    del held
    assert count_languages() <= MAX_LANGUAGES


def test_bounded_with_repeated_tags_mixed_in():
    for n in range(20_000):
        Language.get("en-US")
        Language.get(f"en-{n:06x}")
        Language.get("zh-Hant")
    assert count_languages() <= MAX_LANGUAGES


# ---------------------------------------------------------------- spellings


def _retained_bytes(func, warm):
    warm()
    gc.collect()
    tracemalloc.start()
    try:
        before = tracemalloc.get_traced_memory()[0]
        func()
        gc.collect()
        return tracemalloc.get_traced_memory()[0] - before
    finally:
        tracemalloc.stop()


def test_spellings_get_memory_levels_off():
    def run():
        for tag in spellings(30_000):
            Language.get(tag)

    retained = _retained_bytes(run, lambda: Language.get("en-Latn-US-oxendict"))
    assert retained <= 3_000_000


def test_spellings_get_unnormalized_memory_levels_off():
    def run():
        for tag in spellings(30_000):
            Language.get(tag, normalize=False)

    retained = _retained_bytes(
        run, lambda: Language.get("en-Latn-US-oxendict", normalize=False)
    )
    assert retained <= 3_000_000


def test_spellings_tag_is_valid_memory_levels_off():
    def run():
        for tag in spellings(30_000):
            tag_is_valid(tag)

    retained = _retained_bytes(run, lambda: tag_is_valid("en-Latn-US-oxendict"))
    assert retained <= 3_000_000


def test_spellings_underscore_memory_levels_off():
    def run():
        for tag in spellings(30_000, base="de_latn_de_1996"):
            standardize_tag(tag)

    retained = _retained_bytes(run, lambda: standardize_tag("de_Latn_DE_1996"))
    assert retained <= 3_000_000


def test_spellings_all_equal_same_language():
    first = Language.get("en-Latn-US-oxendict")
    for tag in list(spellings(300)):
        got = Language.get(tag)
        assert got.to_tag() == "en-Latn-US-oxendict"
        assert got is first
    assert Language.get("en_Latn_us_OXENDICT") is first


def test_spellings_object_count_bounded():
    for tag in spellings(30_000):
        Language.get(tag)
    assert count_languages() <= MAX_LANGUAGES


# ---------------------------------------------------------------- identity


def test_get_twice_returns_same_object():
    for normalize in (True, False):
        a = Language.get("en-US", normalize=normalize)
        b = Language.get("en-US", normalize=normalize)
        assert a is b


def test_get_twice_same_for_new_tags_after_churn():
    churn_get(20_000)
    for n in range(20_000, 22_000):
        tag = f"en-{n:06x}"
        a = Language.get(tag)
        b = Language.get(tag)
        assert a is b
        c = Language.get(tag, normalize=False)
        d = Language.get(tag, normalize=False)
        assert c is d


def test_get_twice_same_for_new_tags_interleaved_with_churn():
    for n in range(12_000):
        tag = f"{letters(n, 3)}-{n:06x}"
        a = Language.get(tag)
        assert Language.get(tag) is a
    assert count_languages() <= MAX_LANGUAGES


def test_make_twice_returns_same_object():
    a = Language.make(language="en", script="Latn", territory="US")
    b = Language.make(language="en", script="Latn", territory="US")
    assert a is b
    c = Language.make(language="en", variants=["oxendict"], extlangs=["abc"])
    d = Language.make(language="en", variants=("oxendict",), extlangs=("abc",))
    assert c is d


def test_make_twice_same_for_new_values_after_churn():
    churn_get(20_000)
    for n in range(8_000):
        a = Language.make(language="en", variants=[f"{n:06x}"], private=f"x-{n}")
        b = Language.make(language="en", variants=[f"{n:06x}"], private=f"x-{n}")
        assert a is b
        assert a.private == f"x-{n}"


def test_get_language_object_idempotent():
    a = Language.get("en-US")
    assert Language.get(a, normalize=False) is a
    assert Language.get(a) is a


def test_make_and_get_agree():
    assert Language.make(language="en", territory="US") is Language.get("en-US")
    assert Language.make() is Language.get("und")


# ---------------------------------------------------------------- stability of results


KNOWN = [
    ("en_US", "en-US"),
    ("en-Latn", "en"),
    ("sgn-US", "ase"),
    ("sh-QU", "sr-Latn-EU"),
    ("zh-cmn-hans-cn", "zh-Hans-CN"),
    ("spa-latn-mx", "es-MX"),
    ("ja-latn-hepburn", "ja-Latn-hepburn"),
    ("iw", "he"),
]


def check_known():
    for tag, expected in KNOWN:
        assert standardize_tag(tag) == expected
    assert Language.get("en-gb-oed").to_tag() == "en-GB-oxendict"
    assert Language.get("en-gb-oed", normalize=False).to_tag() == "en-gb-oed"
    assert Language.get("sgn-US", normalize=False).to_tag() == "sgn-US"
    assert Language.get("sgn-US").to_tag() == "ase"
    assert Language.get("iw", normalize=False).language == "iw"
    assert Language.get("iw").language == "he"
    assert Language.get("zh-min").to_tag() == "nan-x-zh-min"
    assert Language.get("root").to_tag() == "und"
    assert Language.get("zh-Hant").maximize().to_tag() == "zh-Hant-TW"
    assert Language.get("ja").maximize().to_tag() == "ja-Jpan-JP"
    assert Language.make().maximize().to_tag() == "en-Latn-US"
    assert Language.make(language="en", script="Latn").simplify_script().to_tag() == "en"
    assert tag_is_valid("ja") is True
    assert tag_is_valid("jp") is False
    assert tag_is_valid("spa-Latn-MX") is True
    assert tag_is_valid("spa-MX-Latn") is False


def test_known_results_fresh():
    check_known()


def test_known_results_after_churn():
    churn_get(15_000)
    churn_get(15_000, normalize=False)
    churn_mixed(10_000)
    check_known()


def test_known_results_after_churn_reverse_order():
    check_known()
    for n in range(20_000):
        tag_is_valid(f"en-{n:06x}")
    check_known()


def test_normalize_modes_independent_in_both_orders():
    for order in ((False, True), (True, False)):
        churn_get(3_000)
        results = {}
        for normalize in order:
            results[normalize] = Language.get("sgn-US", normalize=normalize).to_tag()
        assert results == {False: "sgn-US", True: "ase"}
        # a repeat should give the same answers
        assert Language.get("sgn-US", normalize=True).to_tag() == "ase"
        assert Language.get("sgn-US", normalize=False).to_tag() == "sgn-US"


def test_normalize_modes_for_churned_tags():
    for n in range(3_000):
        tag = f"IW-{n:06x}"
        a = Language.get(tag, normalize=True)
        b = Language.get(tag, normalize=False)
        assert a.language == "he"
        assert b.language == "iw"
        assert a.variants == [f"{n:06x}"]


@pytest.mark.parametrize("bad", ["spa-mx-latn", "en-us-latn", "en-a-"])
def test_malformed_tags_still_raise(bad):
    with pytest.raises(LanguageTagError):
        Language.get(bad)
    with pytest.raises(LanguageTagError):
        Language.get(bad)
    churn_get(10_000)
    with pytest.raises(LanguageTagError):
        Language.get(bad)
    with pytest.raises(LanguageTagError):
        Language.get(bad, normalize=False)
    assert tag_is_valid(bad) is False


def test_tag_is_valid_results_not_affected_by_churn():
    for n in range(10_000):
        assert tag_is_valid(f"en-{n:06x}") is False
        if n % 1000 == 0:
            assert tag_is_valid("en-US") is True
            assert tag_is_valid("en-Latn-US") is True
            assert tag_is_valid("xx-notreal-zz") is False


# ---------------------------------------------------------------- held objects


def test_held_objects_keep_values_after_churn():
    held = [Language.get(f"en-{n:06x}") for n in range(8_000)]
    churn_get(20_000)
    churn_mixed(10_000)
    for n, lang in enumerate(held):
        assert lang.to_tag() == f"en-{n:06x}"
        assert lang.language == "en"
        assert list(lang.variants) == [f"{n:06x}"]
        assert lang.territory is None


def test_held_objects_still_work_after_churn():
    held = [Language.get(f"zh-Hant-{n:06x}") for n in range(300)]
    held += [Language.get("zh-Hant"), Language.get("ja"), Language.get("pt")]
    churn_get(20_000)
    for_derived = held[-3:]
    assert for_derived[0].maximize().to_tag() == "zh-Hant-TW"
    assert for_derived[1].maximize().to_tag() == "ja-Jpan-JP"
    assert for_derived[2].maximize().to_tag() == "pt-Latn-BR"
    for n, lang in enumerate(held[:300]):
        assert lang.broader_tags()[0] == f"zh-Hant-{n:06x}"
        assert [str(x) for x in lang.broaden()] == lang.broader_tags()
        assert lang.is_valid() is False
        assert lang.simplify_script().language == "zh"


def test_held_objects_unaffected_by_unrelated_processing():
    a = Language.get("en-US")
    b = Language.make(language="fr", territory="CA")
    churn_mixed(15_000)
    assert a.to_tag() == "en-US"
    assert str(b) == "fr-CA"
    assert Language.get("en-US") is a
    assert Language.make(language="fr", territory="CA") is b
    assert a.update(b).to_tag() == "fr-CA"


def test_derived_values_correct_on_new_objects_after_churn():
    churn_get(20_000)
    lang = Language.get("nn-Latn-NO-x-thingy")
    assert lang.broader_tags() == [
        "nn-Latn-NO-x-thingy",
        "nn-Latn-NO",
        "nn-NO",
        "nn-Latn",
        "nn",
        "und-Latn",
        "und",
    ]
    assert Language.get("arb-Arab").broader_tags() == [
        "arb-Arab",
        "ar-Arab",
        "arb",
        "ar",
        "und-Arab",
        "und",
    ]
    assert Language.make(language="yi", script="Latn").simplify_script().to_tag() == "yi-Latn"
    assert Language.make(language="yi", script="Hebr").simplify_script().to_tag() == "yi"
    assert Language.get("en").update(Language.make(territory="US")).to_tag() == "en-US"


def test_make_preserves_values():
    lang = Language.make(
        language="en",
        extlangs=["abc"],
        script="Latn",
        territory="US",
        variants=["oxendict"],
        private="x-test",
    )
    assert lang.language == "en"
    assert lang.script == "Latn"
    assert lang.territory == "US"
    assert list(lang.extlangs) == ["abc"]
    assert list(lang.variants) == ["oxendict"]
    assert lang.private == "x-test"
    assert lang.to_tag() == "en-abc-Latn-US-oxendict-x-test"
