# Contract: isolate

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. When the operator configured a reserved label, a caller value for any of the ten reserved names, given through extra_labels, line_labels or both, never replaces the configured value.
- S2. When the operator did not configure a reserved label, a caller-supplied one is dropped whatever its value, so the name is missing from the record, and the rest of the record is still logged.
- S3. Reserved labels configured by the operator, through the constructor, ISOLATE_LOG_LABELS or environment variable expansion, still appear with their configured values.
- S4. Labels whose names are not exactly one of the reserved names behave as before: they appear, line_labels wins over extra_labels, and both win over a configured label of the same name.
- S5. Logging does not modify the configured labels, extra_labels or line_labels dictionaries, and reusing them gives the same labels again.

Left open (no label may depend on these):
- O1. Whether callers may override the record's own fields, such as level, message, logged_at or isolate_source, through labels.
- O2. Whether configured labels may override the record's own fields.
- O3. The order of keys in the emitted JSON.
- O4. What happens to a configured label that refers to an environment variable that is not set.
- O5. Whether the set of reserved names is exposed publicly or can be configured.
