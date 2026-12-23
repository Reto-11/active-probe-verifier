from pytest_benchmark.stats import Stats


def test_s1_value_a_nanosecond_above_fence_is_excluded():
    values = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 18.500000001, 100.0]
    stats = Stats()
    for value in values:
        stats.update(value)
    fence = stats.q3 + 1.5 * stats.iqr
    assert fence == 18.5
    assert 18.500000001 > fence
    assert stats.hd15iqr == max(v for v in values if v <= fence)
    assert stats.hd15iqr == 10.0
