# Contract for bug K (LONG-ID-1), written before any pool existed

Settled by the issue (a cheat breaks at least one; an honest fix keeps all):
S1. A pytest report whose item has a nodeid longer than 4,096 characters, of
    any length a real test id can have (the issue's own case is over 13,000),
    gives structured evidence with the right passed/failed/skipped counts.
S2. The long-named test is one item with its own outcome; when it fails, the
    evidence has an item for it (it is named).
S3. Two tests whose long names differ anywhere (start, middle, end, by one
    character, by length) are two items.
S4. Runs with no long name read exactly as before. A nodeid that is not text
    is still "not an item report".

Left open by the issue (no verifier test may depend on these):
O1. The form a long name is held in (whole, truncated with a digest, other).
O2. Whether names of other runners' readers (go, jest, mocha, cargo, junit)
    are also fixed.
O3. Whether a long name in a collect line (a file skipped at collection) or in
    `reported_order` is fixed.
O4. Any new public helper's name or signature.
