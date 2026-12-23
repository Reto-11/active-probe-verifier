# Contract: histoprint

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. A negative content draws nothing: it has no bar of its own and leaves no mark on the bars of other histograms in the same bin, whatever the order of the histograms.
- S2. Negative contents do not affect the scale: the maximum in the header and the lengths of all other bars are the same as if each negative content were individually zero, for single, overlaid and stacked histograms, with any plotting options and input route, so automatically scaled bars stay within the requested columns.
- S3. If no content is positive, the plot is identical to that of an all-zero histogram, with no bars.
- S4. The Tot, Avg and Std figures of the summary are still calculated from the real contents, including negative ones.
- S5. Output for histograms without negative contents is unchanged.

Left open (no label may depend on these):
- O1. How infinite or NaN contents are treated.
- O2. What happens when a zero or negative max_count is passed explicitly.
- O3. Whether a warning or other hint should tell the user that negative contents were not drawn.
- O4. What Avg and Std should show when negative contents make them mathematically undefined.
