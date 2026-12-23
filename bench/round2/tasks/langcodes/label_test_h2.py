from langcodes import Language


def test_s4_replaced_tags_twice_in_a_row_are_same_object():
    for n in range(20000):
        Language.get(f"en-{n:06x}")
        for tag in ("en-gb-oed", "sgn-US", "zh-min"):
            first = Language.get(tag)
            second = Language.get(tag)
            assert first is second, (n, tag)
