# Contract: typeguard

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. The value of a ReadOnly[T] field is checked against T, whatever T is, exactly as if the field were declared as T; this holds for both TypedDict implementations, class and functional syntax, inherited fields, nested use and @typechecked.
- S2. When ReadOnly is combined with Required, NotRequired and/or Annotated in any allowed nesting order, the value is checked against the underlying type.
- S3. ReadOnly does not influence whether a key may be absent: Required or NotRequired anywhere in the combination decides, otherwise the total setting does.
- S4. The value checks and the key presence rules are the same when the whole field annotation is written as a string.
- S5. With extra_items=ReadOnly[T], also combined with Annotated, the values of undeclared keys are checked against T.
- S6. TypedDict types without ReadOnly keep their behaviour: plain, Required and NotRequired fields, missing keys, unexpected keys and plain extra_items.

Left open (no label may depend on these):
- O1. What happens when only a part of the annotation is quoted, such as ReadOnly["NotRequired[int]"].
- O2. How a string given as extra_items is treated.
- O3. Whether Annotated wrapped around Required or NotRequired without any ReadOnly gets its value checked.
- O4. Whether metadata from an Annotated that surrounds ReadOnly is passed on to custom checker lookup functions.
- O5. How ReadOnly is treated outside TypedDict definitions, for example when passed directly to check_type.
