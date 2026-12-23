# jacobi returns inaccurate derivatives with far too small errors for some outputs

For some functions `jacobi` returns a derivative that is clearly wrong for one output, while the other outputs of the same call are fine. The reported error is small, so nothing warns me.

```python
import numpy as np
from jacobi import jacobi

def f(x):
    return np.array([x - 20.16 * x**3 + 256 * x**5, 3 * x])

d, e = jacobi(f, 0.0)
print(d)  # about [0.74375, 3.0], should be [1.0, 3.0]
print(e)  # about 0.00375 for the first output
```

The function is a plain polynomial, which the default `maxgrad=3` should handle to nearly full precision. It looks as if `jacobi` gives up on an output as soon as one iteration has a larger error estimate than an earlier one, even if the extrapolation polynomial is still of low degree. I also see this with functions that return a single number.

**Expected behaviour**

- `jacobi` must not give up on an output because its error estimate failed to improve until an estimate with an extrapolation polynomial of degree `maxgrad` has been made for it. This means the `maxgrad` passed by the caller, not just the default.
- This holds for each output on its own, whatever the other outputs do. It holds for a single number and for arrays of any shape, for outputs of any magnitude, and for every way of calling `jacobi`: scalar or array `x`, `mask`, `diagonal`, `step`, and central, forward or backward derivatives, chosen explicitly or automatically.
- The derivative and error returned for an output are always the pair with the smallest error estimate found for that output. Extra iterations must never replace it with a worse pair, also when `maxiter` runs out early.

**What should stay as it is**

- With `rtol > 0`, an output is finished as soon as its error estimate meets the tolerance, even if degree `maxgrad` has not been reached. Outputs that do not meet it carry on.
- `maxiter` remains a hard limit, even if degree `maxgrad` is not reached by then.
- Once degree `maxgrad` has been reached, iteration for an output ends when its error estimate no longer improves, so a large `maxiter` does not cause needless function calls.
- An output whose error estimate is already at the level of machine precision, relative to its derivative, may be finished early.
- Functions that already give accurate results must continue to do so.
