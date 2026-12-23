# Contract: pyserde

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. A field with both `rename` and `alias` is read from the key serialization writes, so it round-trips for any field type, with a custom field deserializer, and wherever the class is nested.
- S2. The same holds when the key comes from `rename_all` (alone or together with a field `rename`), and aliases are matched exactly as spelled, not case-converted.
- S3. `default` / `default_factory` applies only when neither the serialized key nor any alias is present; present falsy or null values are kept, and a missing field with no default is None if Optional and a SerdeError otherwise.
- S4. The Python attribute name of a renamed field is not accepted as a key for it unless it is listed as an alias; otherwise the field counts as missing.
- S5. When several accepted keys are present, the serialized key wins, then the aliases in listed order.
- S6. Serialization output, fields with only an alias, and fields with only a rename behave as before.

Left open (no label may depend on these):
- O1. How `flatten` interacts with renamed and aliased fields of the flattened class, including Optional flattened classes and flattened fields with defaults.
- O2. How `deny_unknown_fields` treats aliases and the Python attribute names of renamed fields.
- O3. The wording of the error raised when a required field is missing.
- O4. What happens when an alias of one field equals the serialized key of another field.
