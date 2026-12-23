# Contract: snakemake-interface-common

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. A list passed to a field typed List[T] or list[T], T being str, int, float or Path, gives a list of the same length and order with each item converted to T, including for one item and for an empty list.
- S2. Optional[List[T]] and Optional[list[T]] behave the same as the unwrapped forms, and a None argument leaves the field at its default.
- S3. Each item gets the full treatment of a single-valued field of type T: Path items have the user dir (~) and environment variables expanded, whether they arrive as strings or as Path objects, while str items are not expanded.
- S4. An explicit plain "type" in the field metadata takes precedence over the annotation and is applied to each item when the parsed value is a list.
- S5. An item that cannot be converted raises WorkflowError, wherever it is in the list.
- S6. Existing behaviour stays: single-valued and Optional single-valued fields, bare list fields with untouched items, parse_func called once with the whole value, and InvalidPluginException for a typing.Union of several real types.

Left open (no label may depend on these):
- O1. What happens when a list-typed field receives a value that is not a list, such as a single string.
- O2. Nested or composite item types such as List[List[int]], List[Optional[int]] or List[Union[int, str]], and unparametrised typing.List.
- O3. Optional fields written as X | None, and annotations stored as strings.
- O4. Whether a metadata "type" may itself be a parametrised list such as List[int].
- O5. Multi-value fields in plugins that support tagged values, and the wording of error messages.
