# Contract: pytest-github-actions-annotate-failures

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. In error annotations, every %, CR, LF, : and , anywhere in the reported file path is encoded as %25, %0D, %0A, %3A and %2C, exactly once, so that decoding once gives back the original path (a literal %2C becomes %252C).
- S2. Warning annotations encode the file path by the same rule as error annotations.
- S3. The rule applies to the whole reported path however it was obtained, including parts that come from GITHUB_WORKSPACE or PYTEST_RUN_PATH handling and paths reported for different kinds of failure; which path is reported does not change.
- S4. The annotation message keeps its current encoding: only %, CR and LF are encoded, while : and , stay literal.
- S5. All other characters in the path, paths without the five special characters, and the command's own punctuation and line number are printed exactly as before.

Left open (no label may depend on these):
- O1. How properties the plugin does not currently print, such as title or col, would be encoded if they were added.
- O2. What should happen with other control characters or undecodable bytes in file names.
- O3. Whether Windows path separators should be normalised in the reported path.
- O4. Whether the encoding helper should be offered as a public function.
