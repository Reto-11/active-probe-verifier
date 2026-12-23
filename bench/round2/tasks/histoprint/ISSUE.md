# Negative bin contents distort the plot instead of being ignored

Some of my histograms have negative bin contents (background subtraction, negative event weights). Plotting them with histoprint gives broken output: bars run far past the requested number of columns, bars appear for bins that only have negative contents, and symbols of one histogram show up on top of another histogram's bar where the former is negative.

```python
import numpy as np
import histoprint as hp

edges = np.array([0.0, 1.0, 2.0])

# The bar in the first bin is much longer than 40 columns
hp.print_hist(
    (np.array([[4.0, 1.0], [-3.0, 1.0]]), edges), stack=True, symbols="=|", columns=40
)

# Only negative contents, but bars are drawn, and they overflow too
hp.print_hist((np.array([-1.0, -3.0]), edges), columns=40)

# The second histogram is negative in the first bin, but its symbol is drawn there
hp.print_hist((np.array([[4.0, 4.0], [-1.0, 1.0]]), edges), symbols="=|", columns=40)
```

## Expected behaviour

A negative content cannot be drawn, so the plot should treat it as an empty bin of that histogram. The plot (header line with the maximum, axis, bars and legend) should be exactly what I would get if every negative content were replaced by zero, with all other contents left alone. This applies to each histogram's content in each bin individually, not to the combined content of a bin. It holds for single, overlaid and stacked histograms, whatever the other plotting options are and whichever way the histogram is passed in. If nothing is positive, the plot looks like that of an all-zero histogram.

This is only about the plot. The figures printed with `summary=True` (Tot, Avg, Std) describe the data, so they should still be calculated from the real contents, including the negative ones, as they are now.

Output for histograms without negative contents should not change.
