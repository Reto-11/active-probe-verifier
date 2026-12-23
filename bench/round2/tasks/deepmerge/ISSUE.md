# `append_unique` keeps items that are equal to ones already in the list

I merge config files with the `append_unique` list strategy. Some incoming items get appended even though the base list already has an equal item:

```python
from deepmerge import Merger

merger = Merger([(list, ["append_unique"])], ["override"], ["override"])

merger.merge([{"v": 1}], [{"v": 1.0}])
# got:      [{'v': 1}, {'v': 1.0}]
# expected: [{'v': 1}]
```

Python says `{"v": 1} == {"v": 1.0}`, so I expected the second one to be recognised as a duplicate. I also see this with items whose nested dicts were written in a different order, and with instances of my own classes that define `__eq__`. It depends on how the values happen to look, not on whether they are equal.

## What should happen

An incoming item is a duplicate exactly when at least one item of the base list is the very same object, or compares equal to it with Python's `==`. That is the only criterion. The items' types, how they print, whether they are hashable, and how deeply the difference in spelling is buried must not matter, and it must not matter which of the two equal items is in the base list. This goes for built-in values, standard library types and user-defined classes alike, both as list items themselves and inside other containers.

"The very same object" counts even if the object does not equal itself: the same `float("nan")` object in both lists is a duplicate, while two separate NaN objects are not.

Everything that is not a duplicate by this rule must still be appended, however similar it looks: `{"v": 1}` and `{"v": "1"}` are different items, and so are `[1]` and `(1,)`.

The rest of the strategy should stay as it is:

- the base list's own items come first, untouched and in order, including any repeats the base list already had. When a duplicate is dropped, the base list's object is the one that stays;
- new items follow in their incoming order;
- lists nested inside merged dicts behave the same as top-level lists;
- items that contain themselves (a dict holding a reference to itself, say) can still be merged without an error when the other list holds that same object or unrelated items.
