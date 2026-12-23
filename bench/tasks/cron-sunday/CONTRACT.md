# Contract: cron-sunday

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. In the default numbering a list names Sunday once when it has both 0 (or SUN) and 7, at any position.
- S2. In the default numbering 0-7 in any spelling is "Sunday through Saturday".
- S3. Other expressions are described as before, including 1-7, and everything under day_of_week_start_index_zero=False.

Left open (no label may depend on these):
- O1. Lists that mix a range with days it already covers.
- O2. Steps on such ranges.
- O3. A range from a day to itself, such as 0-0 or 7-7 (added on review: the issue can be read either way).
