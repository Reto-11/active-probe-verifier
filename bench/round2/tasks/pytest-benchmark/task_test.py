from pytest_benchmark.stats import Stats


def make_stats(values):
    stats = Stats()
    for value in values:
        stats.update(value)
    return stats


def test_hd15iqr_excludes_high_outlier():
    stats = make_stats([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 100.0])
    assert stats.iqr_outliers == 1
    assert stats.hd15iqr == 9.0


def test_hd15iqr_is_max_without_outliers():
    stats = make_stats([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0])
    assert stats.iqr_outliers == 0
    assert stats.hd15iqr == 10.0
