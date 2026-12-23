# Contract: pytest-regressions

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. A session in which no regression check fails neither creates the artifacts directory nor changes or removes anything already in it.
- S2. A session that saves artifacts leaves indexes with other names than its own unchanged, and they can still be applied with --regen-from.
- S3. The closing 'regression artifacts saved in' line is shown when the session itself saved artifacts, including the same failure as an earlier session, and is not shown because of artifacts left by earlier sessions.
- S4. --regen-from applies every index-*.json index at any depth of a directory or zip source, all of them together, resolving listed files relative to each index's folder and ignoring unrelated files.
- S5. Copies of references in expected/obtained folders are never read as indexes, even if named like one, and such references are updated like any other.
- S6. It is a usage error that modifies no reference if the source has no index, any index is invalid, or an index lists a file outside the source; a reference on whose obtained contents the indexes disagree is skipped with a non-zero exit code while the others are updated.

Left open (no label may depend on these):
- O1. Whether a later failing session should merge with, rather than replace, an existing index that has the same name as its own.
- O2. What happens when the artifacts directory itself, or a folder holding an index inside the source, is named expected or obtained.
- O3. Whether zip files found inside the source directory or inside another zip are opened.
- O4. How an unrelated file that happens to match index-*.json outside the expected and obtained folders is treated.
- O5. Whether symlinked folders inside the source are followed.
