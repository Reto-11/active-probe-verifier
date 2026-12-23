# deep_equals reports object-dtype numpy arrays with different contents as equal

I use `deep_equals` to compare nested results in my tests. Some comparisons passed although the data was clearly different. All of them involved numpy arrays with `dtype=object`.

```python
import numpy as np
from skbase.utils.deep_equals import deep_equals

x = np.array([1, 2, 3], dtype=object)
y = np.array([1, 2, 4], dtype=object)

deep_equals(x, y)                   # True, should be False
deep_equals(x, y, return_msg=True)  # (True, ''), should be (False, '[2]...')
```

## Expected behaviour

Two object-dtype arrays of the same shape are equal exactly when every element of one is equal to the element at the same position (same indices) in the other. This holds for any number of dimensions and any size, and the memory layout of the arrays makes no difference.

Whether two elements are equal is decided by what `deep_equals` says about these two objects on their own, with the same `plugins` if any were passed. So the usual rules apply at every position: values of different type are not equal (`2` and `2.0`, or `1` and `True`), NaN is equal to NaN, and lists, dicts and arrays stored as elements are compared by their contents.

The result must also be right when the object array is itself inside a list, a tuple, a dict or another object array.

With `return_msg=True`, comparing two object arrays of the same shape that are not equal returns `False` and a message that starts with `[i]`. Here `i` is the position of the first element that differs, counted from 0 in row-major order (last axis fastest), also for multi-dimensional arrays. If the arrays are equal, the result is `(True, "")`.

Everything else about comparing arrays should stay as it is:

- arrays that differ in number of dimensions, shape or dtype are not equal, even if their values look the same
- empty object arrays of the same shape are equal, and zero-dimensional object arrays are compared by their single element
- numeric and string arrays compare as they do today, including NaN being equal to NaN in float arrays
