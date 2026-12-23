# `hd15iqr` reports an outlier instead of the highest value within the fence

The `hd15iqr` statistic is described as the Tukey-style highest datum within 1.5 IQR over Q3. When my benchmark has slow outliers, the value I get is itself one of those outliers.

```python
from pytest_benchmark.stats import Stats

stats = Stats()
for value in 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 100.0:
    stats.update(value)

print(stats.q1, stats.q3, stats.iqr)  # 3.0 8.0 5.0
print(stats.iqr_outliers)             # 1
print(stats.hd15iqr)                  # 100.0, expected 9.0
```

The upper fence here is `8.0 + 1.5 * 5.0 = 15.5`. `100.0` is beyond it and is counted in `iqr_outliers`, yet it is also reported as the highest value within the fence.

## Expected behaviour

`hd15iqr` should be the largest recorded value that is less than or equal to `q3 + 1.5 * iqr`, using the `q1`, `q3` and `iqr` that the same `Stats` object reports. The fence is inclusive, which matches `iqr_outliers`: only values strictly beyond a fence are outliers. The result is always one of the recorded values, never the computed fence itself.

This should hold for any non-empty set of recorded values, however many of them lie above the fence and whatever order they were recorded in. `Stats.as_dict()` should report the same number as the attribute.

When nothing lies above the upper fence, `hd15iqr` is already the maximum, and that should stay so, including for very small samples and a single recorded value. The other statistics, including `ld15iqr`, the quartiles and the outlier counts, look right to me and should keep their current values.
