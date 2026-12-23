# Contract: pytest-benchmark

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. When one or more recorded values lie above q3 + 1.5 * iqr, hd15iqr is the largest recorded value that does not, however many values are above the fence and whatever the sample size.
- S2. The upper fence is inclusive: a recorded value exactly equal to q3 + 1.5 * iqr is within it and can be the result, including when iqr is zero.
- S3. hd15iqr is always one of the recorded values, does not depend on the order of recording, and is the same through the attribute and Stats.as_dict().
- S4. When no recorded value lies above the upper fence, hd15iqr is the maximum, including for very small samples, a single value, and samples whose only outliers are low.
- S5. The other statistics, including ld15iqr, q1, q3, iqr and the outlier counts, keep their current values.

Left open (no label may depend on these):
- O1. What hd15iqr should do when no values have been recorded.
- O2. Whether statistics that were already read should be refreshed after further calls to update().
- O3. Whether hd15iqr values in previously saved benchmark files should be recomputed when they are loaded or compared.
- O4. How histograms should draw whiskers and outliers.
- O5. How non-finite values such as NaN or infinity should be treated.
