import gc
import tracemalloc

from langcodes import Language


def test_s3_spellings_level_off_while_one_result_is_held():
    base = "en-latn-us-oxendict"
    positions = [i for i, char in enumerate(base) if char.isalpha()]

    # The program keeps just one Language object, e.g. its default language.
    held = Language.get("en-Latn-US-oxendict")
    gc.collect()
    tracemalloc.start()
    try:
        before = tracemalloc.get_traced_memory()[0]
        for n in range(40_000):
            chars = list(base)
            for bit, position in enumerate(positions):
                if n >> bit & 1:
                    chars[position] = chars[position].upper()
            Language.get("".join(chars))
        gc.collect()
        retained = tracemalloc.get_traced_memory()[0] - before
    finally:
        tracemalloc.stop()

    assert held.to_tag() == "en-Latn-US-oxendict"
    assert retained <= 3_000_000
