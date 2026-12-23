import gc

from langcodes import Language


def _derive_everything(tag):
    # Follow the public deriving methods from one parsed tag, then drop it all.
    pending = [Language.get(tag)]
    seen = {str(pending[0])}
    while pending:
        lang = pending.pop()
        for derived in (
            lang.prefer_macrolanguage(),
            lang.maximize(),
            lang.assume_script(),
            lang.simplify_script(),
        ):
            if str(derived) not in seen:
                seen.add(str(derived))
                pending.append(derived)


def test_s2_chained_derivations_stay_bounded():
    for n in range(6000):
        _derive_everything(f"arb-x-{n:06x}")

    gc.collect()
    alive = sum(type(o) is Language for o in gc.get_objects())
    assert alive <= 5000
