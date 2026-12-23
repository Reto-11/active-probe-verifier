# normalize_or_copy copies float16 vectors that are already normalized

`vicinity.utils.normalize_or_copy` is supposed to hand back my array untouched when its vectors already have unit length. With `float16` data it usually returns a new, renormalized array instead, even if the vectors have just come out of `normalize`.

```python
import numpy as np
from vicinity.utils import normalize, normalize_or_copy

v = normalize(np.ones((4, 3), dtype=np.float16))
print(normalize_or_copy(v) is v)  # False, expected True
```

For a large `float16` matrix this means an unnecessary copy, and the values can shift slightly as well.

## Expected behaviour

A `float16` array whose vectors are unit length, up to the rounding that `float16` storage and arithmetic unavoidably introduce, should be returned as the very same object. This should hold for a single 1-D vector and for a 2-D matrix of row vectors, for any number of rows or dimensions, and whether the vectors were normalized in `float16` or normalized in a higher precision and then cast down.

All-zero vectors have no direction and should keep being ignored in this decision: a matrix of unit rows and zero rows, or of zero rows only, counts as already normalized.

Vectors that really are not unit length must still be normalized. In `float16`, a length that is off by 1% or more is a real difference, not rounding. If even one non-zero row is off like that, the result should be a new `float16` array in which every non-zero row has unit length and zero rows stay zero, and the input must not be modified.

Other input types work fine for me today and should stay as they are:

- `float32` and `float64`: normalized input is returned as the same object, while vectors whose length is off by as little as 0.0001 are still normalized into a new array of the same dtype.
- Integer arrays: input whose rows already have length 1 is returned as the same object, and other non-zero vectors are normalized into a new floating-point array.

I have only looked at ordinary C-ordered arrays.
