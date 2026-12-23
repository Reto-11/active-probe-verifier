import gc

from langcodes import Language


def test_s2_repeated_derivation_keeps_at_most_5000_objects():
    # 500 distinct tags, processed as a batch; only the latest results are held.
    langs = [Language.get(f"en-x-{n:06x}") for n in range(500)]
    for _ in range(20):
        langs = [lang.assume_script() for lang in langs]
        langs = [lang.simplify_script() for lang in langs]

    # Results are still correct.
    assert langs[0].to_tag() == "en-x-000000"

    # Drop all of the program's own references.
    del langs
    gc.collect()

    alive = sum(type(o) is Language for o in gc.get_objects())
    assert alive <= 5000
