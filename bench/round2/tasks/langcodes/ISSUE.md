# Memory keeps growing for as long as new language tags keep coming in

We run a long-lived service that checks and normalises language tags sent by clients. Its memory climbs steadily and never comes back down, even though we keep none of the results. Every distinct well-formed tag seems to be remembered until the process exits, whether or not it is a valid one.

```python
import gc
from langcodes import Language, tag_is_valid

for n in range(100_000):
    tag_is_valid(f"en-{n:06x}")     # well formed, but not valid

gc.collect()
print(sum(type(o) is Language for o in gc.get_objects()))   # over 100,000
```

What I expect is that the memory the package holds on to levels off, however many tags have gone by:

- Once my program has dropped its own references, the package should be keeping no more than 5,000 `Language` objects alive in total. This applies to any kind of well-formed tag, with or without `normalize`, and to every way of obtaining a `Language`: parsing a tag (directly or through helpers such as `tag_is_valid` and `standardize_tag`), building one with `Language.make`, or deriving one from another with methods such as `update`, `maximize`, `simplify_script` or `broaden`.
- Tags that are only spelled differently (`en-latn-us`, `EN-Latn-US`, `en_Latn_us`, ...) all mean the same language, but seeing tens of thousands of spellings makes memory grow too. That should also level off, at no more than 3 MB retained for short tags like these.

Everything else should stay as it is today:

- Making the same request twice in a row, either `Language.get` with the same tag and options or `Language.make` with the same values, gives back the very same object. That has to hold for new tags at any point in the life of the process, not only for the first ones it sees.
- Results do not depend on what was processed before. A tag gives the same answer after many thousands of others as it does in a fresh process, with `normalize=True` and `normalize=False` each giving their own answer, and malformed tags still raise `LanguageTagError`.
- `Language` objects my program is still holding keep working and keep their values, however many I hold and however many other tags are processed in the meantime.
