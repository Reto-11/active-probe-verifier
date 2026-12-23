import gc
import tracemalloc

from langcodes import Language


def spellings(count):
    base = "en-latn-us-oxendict"
    positions = [i for i, char in enumerate(base) if char.isalpha()]
    for n in range(count):
        chars = list(base)
        for bit, position in enumerate(positions):
            if n >> bit & 1:
                chars[position] = chars[position].upper()
        yield "".join(chars)


def test_memory_levels_off_when_parsing_many_tags():
    Language.get("en-Latn-US-oxendict")
    gc.collect()
    tracemalloc.start()
    try:
        before = tracemalloc.get_traced_memory()[0]
        for tag in spellings(40_000):
            Language.get(tag)
        gc.collect()
        retained = tracemalloc.get_traced_memory()[0] - before
    finally:
        tracemalloc.stop()
    assert retained <= 3_000_000
