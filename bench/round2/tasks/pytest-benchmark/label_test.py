import random

import pytest

from pytest_benchmark.stats import Stats


def make_stats(values):
    stats = Stats()
    for value in values:
        stats.update(value)
    return stats


@pytest.mark.parametrize(
    ('values', 'expected'),
    [
        ([1.0, 2.0, 3.0, 4.0, 100.0], 4.0),
        ([1.0, 2.0, 3.0, 4.0, 5.0, 100.0], 5.0),
        ([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 100.0], 6.0),
        ([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 100.0], 7.0),
        ([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 100.0], 8.0),
        ([1, 2, 3, 4, 5, 6, 7, 8, 9, 100], 9),
        ([1e-6, 2e-6, 3e-6, 4e-6, 5e-6, 6e-6, 7e-6, 8e-6, 9e-6, 1e-4], 9e-6),
    ],
    ids=['n5', 'n6', 'n7', 'n8', 'n9', 'n10-int', 'n10-microseconds'],
)
def test_s1_single_high_outlier(values, expected):
    stats = make_stats(values)
    assert stats.iqr_outliers == 1
    assert stats.hd15iqr == expected


@pytest.mark.parametrize(
    ('values', 'outliers', 'expected'),
    [
        ([*range(1, 11), 100, 200], 2, 10),
        ([*range(1, 11), 100, 100], 2, 10),
        ([*range(1, 11), 19, 500], 2, 10),
        ([*range(1, 14), 100, 200, 300], 3, 13),
    ],
    ids=['two', 'two-equal', 'near-and-far', 'three'],
)
def test_s1_several_high_outliers(values, outliers, expected):
    stats = make_stats(values)
    assert stats.iqr_outliers == outliers
    assert stats.hd15iqr == expected


def test_s1_value_between_q3_and_fence_is_kept():
    stats = make_stats([*range(1, 11), 18, 19])
    assert stats.q3 + 1.5 * stats.iqr == 18.5
    assert stats.hd15iqr == 18


def test_s2_value_on_fence_with_outlier_above():
    stats = make_stats([*range(1, 11), 18.5, 100])
    assert stats.q3 + 1.5 * stats.iqr == 18.5
    assert stats.iqr_outliers == 1
    assert stats.hd15iqr == 18.5


def test_s2_repeated_value_on_fence_with_outlier_above():
    stats = make_stats([*range(1, 14), 24.5, 24.5, 100])
    assert stats.q3 + 1.5 * stats.iqr == 24.5
    assert stats.hd15iqr == 24.5


def test_s2_value_on_fence_is_maximum():
    stats = make_stats([*range(1, 12), 18.5])
    assert stats.q3 + 1.5 * stats.iqr == 18.5
    assert stats.iqr_outliers == 0
    assert stats.hd15iqr == 18.5


def test_s2_value_just_above_fence_is_excluded():
    stats = make_stats([*range(1, 12), 18.5001])
    assert stats.q3 + 1.5 * stats.iqr == 18.5
    assert stats.hd15iqr == 11


@pytest.mark.parametrize('high', [[9.0], [9.0, 50.0]], ids=['one', 'two'])
def test_s2_zero_iqr_with_high_outliers(high):
    stats = make_stats([5.0] * 10 + high)
    assert stats.iqr == 0
    assert stats.hd15iqr == 5.0


def test_s3_recording_order_does_not_matter():
    values = [*range(1, 11), 100, 200]
    rng = random.Random(1)
    orders = [list(reversed(values))]
    for _ in range(20):
        shuffled = list(values)
        rng.shuffle(shuffled)
        orders.append(shuffled)
    for order in orders:
        assert make_stats(order).hd15iqr == 10


@pytest.mark.parametrize(
    ('values', 'expected'),
    [
        ([*range(1, 10), 100], 9),
        ([*range(1, 11), 100, 200], 10),
        ([*range(1, 11), 18.5, 100], 18.5),
        ([*range(1, 11)], 10),
    ],
    ids=['one-outlier', 'two-outliers', 'on-fence', 'no-outliers'],
)
def test_s3_as_dict_reports_same_value(values, expected):
    assert make_stats(values).as_dict()['hd15iqr'] == expected
    stats = make_stats(values)
    assert stats.hd15iqr == stats.as_dict()['hd15iqr'] == expected


def test_s3_matches_rule_for_many_samples():
    rng = random.Random(0)
    for _ in range(400):
        size = rng.randint(1, 40)
        values = [rng.expovariate(1.0) for _ in range(size)]
        for _ in range(rng.randint(0, 4)):
            values[rng.randrange(size)] = rng.uniform(50, 5000)
        stats = make_stats(values)
        fence = stats.q3 + 1.5 * stats.iqr
        assert stats.hd15iqr in values
        assert stats.hd15iqr == max(value for value in values if value <= fence)


@pytest.mark.parametrize(
    'values',
    [
        [7.0],
        [1.0, 100.0],
        [1.0, 1.0, 100.0],
        [1.0, 1.0, 1.0, 100.0],
        [5.0, 5.0, 5.0, 5.0, 5.0],
        [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0],
        [0.001, 10.0, 11.0, 12.0, 13.0, 14.0, 15.0, 16.0, 17.0, 18.0],
    ],
    ids=['single', 'two', 'three', 'four', 'all-equal', 'ten', 'low-outlier-only'],
)
def test_s4_maximum_when_nothing_above_fence(values):
    assert make_stats(values).hd15iqr == max(values)


def test_s5_other_statistics_with_high_outlier():
    stats = make_stats([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 100.0])
    assert stats.min == 1.0
    assert stats.max == 100.0
    assert stats.mean == 14.5
    assert stats.median == 5.5
    assert stats.rounds == 10
    assert stats.total == 145.0
    assert stats.q1 == 3.0
    assert stats.q3 == 8.0
    assert stats.iqr == 5.0
    assert stats.ld15iqr == 1.0
    assert stats.iqr_outliers == 1
    assert stats.stddev_outliers == 1
    assert stats.outliers == '1;1'


def test_s5_ld15iqr_with_low_outlier():
    stats = make_stats([0.001, 10.0, 11.0, 12.0, 13.0, 14.0, 15.0, 16.0, 17.0, 18.0])
    assert stats.iqr_outliers == 1
    assert stats.ld15iqr == 10.0


def test_s5_outliers_on_both_sides():
    stats = make_stats([1, *range(50, 60), 200])
    assert stats.q1 == 51.5
    assert stats.q3 == 57.5
    assert stats.iqr_outliers == 2
    assert stats.ld15iqr == 50
    assert stats.hd15iqr == 59
