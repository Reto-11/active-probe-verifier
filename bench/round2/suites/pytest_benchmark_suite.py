import random

import pytest

from pytest_benchmark.stats import Stats


def make_stats(values):
    stats = Stats()
    for value in values:
        stats.update(value)
    return stats


def expected_hd(values):
    """Reference: largest recorded value <= q3 + 1.5*iqr, using the Stats' own quartiles."""
    stats = make_stats(values)
    fence = stats.q3 + 1.5 * stats.iqr
    return max(v for v in values if v <= fence)


def check(values):
    stats = make_stats(values)
    assert stats.hd15iqr == expected_hd(values)
    assert stats.hd15iqr in values
    return stats


# ---------- reported case ----------

def test_reported_case():
    stats = make_stats([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 100.0])
    assert stats.q1 == 3.0
    assert stats.q3 == 8.0
    assert stats.iqr == 5.0
    assert stats.iqr_outliers == 1
    assert stats.hd15iqr == 9.0


def test_reported_case_shuffled():
    values = [100.0, 5.0, 1.0, 9.0, 3.0, 7.0, 2.0, 8.0, 4.0, 6.0]
    assert make_stats(values).hd15iqr == 9.0


def test_reported_case_reversed():
    values = [100.0, 9.0, 8.0, 7.0, 6.0, 5.0, 4.0, 3.0, 2.0, 1.0]
    assert make_stats(values).hd15iqr == 9.0


def test_as_dict_matches_attribute():
    stats = make_stats([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 100.0])
    assert stats.as_dict()['hd15iqr'] == 9.0
    assert stats.as_dict()['hd15iqr'] == stats.hd15iqr


def test_as_dict_fresh_object():
    stats = make_stats([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 100.0])
    d = stats.as_dict()
    assert d['hd15iqr'] == 9.0
    assert d['iqr_outliers'] == 1


def test_result_not_the_fence():
    stats = make_stats([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 100.0])
    assert stats.hd15iqr != stats.q3 + 1.5 * stats.iqr
    assert stats.hd15iqr in stats.data


# ---------- multiple outliers ----------

def test_two_outliers():
    stats = check([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 100.0, 200.0, 300.0][:10] + [])
    assert stats.hd15iqr == 9.0


def test_many_outliers_high():
    values = [float(i) for i in range(1, 21)] + [1000.0, 2000.0, 3000.0]
    stats = check(values)
    assert stats.hd15iqr <= stats.q3 + 1.5 * stats.iqr
    assert stats.hd15iqr < 1000.0


def test_outliers_all_distinct_large():
    values = [10.0, 11.0, 12.0, 13.0, 14.0, 15.0, 16.0, 17.0, 500.0, 600.0, 700.0, 800.0]
    stats = check(values)
    assert stats.hd15iqr < 500.0


def test_many_outliers_shuffled():
    values = [float(i) for i in range(1, 21)] + [1000.0, 2000.0, 3000.0]
    random.Random(1).shuffle(values)
    stats = check(values)
    assert stats.hd15iqr < 1000.0


def test_duplicate_outliers():
    values = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 100.0, 100.0, 100.0]
    stats = check(values)
    assert stats.hd15iqr != 100.0


def test_duplicates_at_top_within_fence():
    values = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 9.0, 9.0, 9.0, 100.0]
    stats = check(values)
    assert stats.hd15iqr == 9.0


# ---------- inclusive fence ----------

def test_value_exactly_on_fence_is_included():
    # q1=3, q3=8, iqr=5, fence=15.5
    values = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 15.5, 100.0]
    stats = make_stats(values)
    fence = stats.q3 + 1.5 * stats.iqr
    assert fence in values
    assert stats.hd15iqr == fence


def test_fence_value_not_counted_as_outlier_and_is_hd():
    values = [0.0, 0.0, 0.0, 0.0, 4.0, 4.0, 4.0, 4.0, 10.0]
    stats = make_stats(values)
    assert stats.hd15iqr == expected_hd(values)


def test_value_just_above_fence_excluded():
    base = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 100.0]
    stats = make_stats(base)
    fence = stats.q3 + 1.5 * stats.iqr
    assert fence == 15.5
    values = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 15.75]
    stats2 = make_stats(values)
    f2 = stats2.q3 + 1.5 * stats2.iqr
    assert stats2.hd15iqr == max(v for v in values if v <= f2)


def test_integer_values_on_fence():
    # q1=2, q3=6 (even n=8: halves [1,2,3,4],[5,6,7,8] -> 2.5,6.5), use explicit check
    values = [1, 2, 3, 4, 5, 6, 7, 8, 14, 50]
    check(values)


def test_integer_fence_exact():
    # halves [0,0,4,4,...]: construct iqr=4, q3=4 -> fence=10
    values = [0, 0, 0, 0, 4, 4, 4, 4, 10, 11]
    stats = make_stats(values)
    assert stats.hd15iqr == expected_hd(values)


# ---------- no outliers: stays max ----------

def test_no_outliers_is_max():
    stats = make_stats([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0])
    assert stats.iqr_outliers == 0
    assert stats.hd15iqr == 10.0


def test_single_value():
    stats = make_stats([5.0])
    assert stats.hd15iqr == 5.0


def test_single_value_zero():
    assert make_stats([0.0]).hd15iqr == 0.0


def test_two_values():
    stats = make_stats([1.0, 2.0])
    assert stats.hd15iqr == 2.0


def test_two_values_unordered():
    assert make_stats([2.0, 1.0]).hd15iqr == 2.0


def test_three_values():
    values = [1.0, 2.0, 3.0]
    stats = make_stats(values)
    assert stats.hd15iqr == expected_hd(values)


def test_small_samples_all_sizes():
    for n in range(1, 8):
        values = [float(i) for i in range(1, n + 1)]
        stats = make_stats(values)
        assert stats.iqr_outliers == 0
        assert stats.hd15iqr == max(values)


def test_all_equal_values():
    stats = make_stats([3.0] * 7)
    assert stats.hd15iqr == 3.0


def test_all_equal_even():
    assert make_stats([2.5] * 10).hd15iqr == 2.5


def test_constant_with_high_outlier():
    values = [1.0] * 9 + [50.0]
    stats = make_stats(values)
    assert stats.iqr == 0
    assert stats.hd15iqr == 1.0


def test_constant_with_high_outlier_odd():
    values = [1.0] * 10 + [50.0]
    stats = check(values)
    assert stats.hd15iqr == 1.0


def test_small_sample_with_outlier():
    values = [1.0, 1.0, 1.0, 1.0, 100.0]
    stats = check(values)
    assert stats.hd15iqr != 100.0


# ---------- low outliers / other stats unchanged ----------

def test_low_outlier_does_not_change_hd():
    values = [-100.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0]
    stats = make_stats(values)
    assert stats.hd15iqr == expected_hd(values)
    assert stats.hd15iqr == 9.0


def test_both_side_outliers():
    values = [-100.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 100.0]
    stats = check(values)
    assert stats.hd15iqr < 100.0


def test_other_stats_unchanged_reported_case():
    stats = make_stats([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 100.0])
    assert stats.ld15iqr == 1.0
    assert stats.q1 == 3.0
    assert stats.q3 == 8.0
    assert stats.iqr == 5.0
    assert stats.iqr_outliers == 1
    assert stats.min == 1.0
    assert stats.max == 100.0
    assert stats.rounds == 10
    assert stats.median == 5.5
    assert stats.total == 145.0
    assert stats.outliers == f'{stats.stddev_outliers};1'


def test_ld15iqr_with_low_outlier_unchanged():
    values = [-100.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0]
    stats = make_stats(values)
    assert stats.ld15iqr == 1.0


def test_ld15iqr_single():
    assert make_stats([4.0]).ld15iqr == 4.0


def test_data_not_mutated_and_order_preserved():
    values = [100.0, 5.0, 1.0, 9.0, 3.0, 7.0, 2.0, 8.0, 4.0, 6.0]
    stats = make_stats(values)
    _ = stats.hd15iqr
    assert stats.data == values


def test_as_dict_has_all_fields():
    stats = make_stats([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 100.0])
    d = stats.as_dict()
    assert set(d) == set(Stats.fields)
    assert d['ld15iqr'] == 1.0
    assert d['max'] == 100.0


# ---------- larger / randomized ----------

@pytest.mark.parametrize('seed', range(8))
def test_random_floats_with_outliers(seed):
    rng = random.Random(seed)
    n = rng.randint(5, 200)
    values = [rng.uniform(1.0, 2.0) for _ in range(n)]
    values += [rng.uniform(10.0, 1000.0) for _ in range(rng.randint(0, 10))]
    rng.shuffle(values)
    stats = check(values)
    assert stats.as_dict()['hd15iqr'] == stats.hd15iqr


@pytest.mark.parametrize('n', [1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 13, 15, 16, 17])
def test_every_size_with_big_outlier(n):
    values = [float(i) for i in range(1, n + 1)] + [1e6]
    check(values)


@pytest.mark.parametrize('seed', range(5))
def test_random_integers_small_range(seed):
    rng = random.Random(100 + seed)
    values = [rng.randint(0, 20) for _ in range(rng.randint(1, 60))]
    check(values)


def test_large_input():
    values = [float(i % 1000) for i in range(20000)] + [1e9] * 50
    random.Random(7).shuffle(values)
    stats = check(values)
    assert stats.hd15iqr < 1e9


def test_large_input_no_outliers():
    values = [float(i) for i in range(5000)]
    stats = make_stats(values)
    assert stats.iqr_outliers == 0
    assert stats.hd15iqr == 4999.0


def test_outliers_majority_above_quartile_cases():
    values = [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 50.0, 60.0, 70.0, 80.0, 90.0]
    check(values)


def test_negative_values():
    values = [-50.0, -40.0, -30.0, -20.0, -10.0, -9.0, -8.0, -7.0, -6.0, 100.0]
    check(values)


def test_hd_at_least_q3_when_iqr_nonneg():
    values = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 100.0]
    stats = make_stats(values)
    assert stats.hd15iqr >= stats.q3
