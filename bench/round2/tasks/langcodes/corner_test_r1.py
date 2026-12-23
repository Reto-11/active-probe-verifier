import gc

from langcodes import Language


def test_s2_derived_objects_stay_bounded():
    p = level1 = d = None
    for n in range(5000):
        p = Language.get(f"arb-Arab-v{n:05d}")
        level1 = [p.simplify_script(), p.prefer_macrolanguage(), p.maximize()]
        for d in level1:
            d.simplify_script()
            d.prefer_macrolanguage()
            d.maximize()
    del p, level1, d
    gc.collect()
    alive = sum(type(o) is Language for o in gc.get_objects())
    assert alive <= 5000
