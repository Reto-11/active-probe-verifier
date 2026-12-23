# Values of `ReadOnly[...]` fields in a `TypedDict` are not type checked

When a `TypedDict` field is declared with `ReadOnly[...]` (PEP 705), typeguard accepts any value for it:

```python
from typeguard import check_type
from typing_extensions import ReadOnly, TypedDict

class Movie(TypedDict):
    title: str
    year: ReadOnly[int]

check_type({"title": "Alien", "year": "foo"}, Movie)  # passes silently
```

I expected a `TypeCheckError`, exactly as I get with `year: int`.

`ReadOnly` only says that the item should not be reassigned. For checking a value, a field declared with it should behave just like the same field with `ReadOnly[...]` taken away, whatever the type inside it is:

- A field may combine `ReadOnly` with `Required` or `NotRequired`, and with `Annotated`, nested in any order that `TypedDict` allows. The value must always be checked against the underlying type.
- `ReadOnly` has no influence on whether the key may be absent. That is still decided by `Required` or `NotRequired` wherever it appears in such a combination, and otherwise by the `total` setting of the class.
- It should not matter whether the field's annotation is written directly or entirely as a string, e.g. `"ReadOnly[int]"`.
- The same goes for the type of undeclared keys: with `class Movie(TypedDict, extra_items=ReadOnly[int])`, extra values must be checked as they are with `extra_items=int`. `ReadOnly` may be combined with `Annotated` there too.

This should hold for `TypedDict` from both `typing` and `typing_extensions`, however the type is defined (class or functional syntax, inherited fields) and wherever it is used (`check_type`, `@typechecked`, nested in other types).

Values that match the underlying type must be accepted. `TypedDict` types that don't use `ReadOnly` should behave as they do today, including the errors for missing and unexpected keys.
