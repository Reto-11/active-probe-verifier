from pytest_benchmark.stats import Stats


def test_s1_value_slightly_above_fence_is_excluded():
    values = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 18.500000000001]
    stats = Stats()
    for value in values:
        stats.update(value)
    fence = stats.q3 + 1.5 * stats.iqr
    assert fence == 18.5
    assert values[-1] > fence
    assert stats.hd15iqr == 11.0
