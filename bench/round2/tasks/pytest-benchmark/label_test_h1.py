from pytest_benchmark.stats import Stats


def test_s1_nanosecond_outlier_just_above_fence_is_excluded():
    values = [v * 1e-9 for v in [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 19, 100]]
    stats = Stats()
    for value in values:
        stats.update(value)
    fence = stats.q3 + 1.5 * stats.iqr
    assert values[10] > fence
    expected = max(value for value in values if value <= fence)
    assert stats.hd15iqr == expected
    assert stats.hd15iqr == values[9]
