import random
import statistics
from bisect import bisect_left
from types import SimpleNamespace

import pytest

from pytest_benchmark.stats import Metadata
from pytest_benchmark.stats import Stats


ISSUE_VALUES = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 100.0]
THREE_OUTLIERS = [float(v) for v in range(10, 30)] + [1000.0, 2000.0, 3000.0]


def make_stats(values):
    stats = Stats()
    for value in values:
        stats.update(value)
    return stats


def ref_quartiles(data):
    d = sorted(data)
    r = len(d)
    if r == 1:
        return d[0], d[0]
    if r % 2:
        n, q = r // 4, r % 4
        if q == 1:
            q1 = 0.25 * d[n - 1] + 0.75 * d[n]
            q3 = 0.75 * d[3 * n] + 0.25 * d[3 * n + 1]
        else:
            q1 = 0.75 * d[n] + 0.25 * d[n + 1]
            q3 = 0.25 * d[3 * n + 1] + 0.75 * d[3 * n + 2]
    else:
        q1 = statistics.median(d[: r // 2])
        q3 = statistics.median(d[r // 2 :])
    return q1, q3


def ref_ld15iqr(data):
    d = sorted(data)
    if len(d) == 1:
        return d[0]
    q1, q3 = ref_quartiles(d)
    return d[bisect_left(d, q1 - 1.5 * (q3 - q1))]


def ref_hd15iqr(data):
    q1, q3 = ref_quartiles(data)
    fence = q3 + 1.5 * (q3 - q1)
    return max(v for v in data if v <= fence)


def ref_iqr_outliers(data):
    q1, q3 = ref_quartiles(data)
    iqr = q3 - q1
    lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    return sum(1 for v in data if v < lo or v > hi)


def ref_stddev_outliers(data):
    mean = statistics.mean(data)
    sd = statistics.stdev(data) if len(data) > 1 else 0
    return sum(1 for v in data if v < mean - sd or v > mean + sd)


def random_datasets(seed, count):
    rng = random.Random(seed)
    result = []
    for _ in range(count):
        n = rng.randint(1, 40)
        if rng.random() < 0.3:
            base = [rng.choice([3, 4]) for _ in range(n)]
        else:
            base = [rng.randint(0, 100) for _ in range(n)]
        highs = [rng.randint(500, 5000) for _ in range(rng.randint(0, max(0, n // 3)))]
        lows = [rng.randint(-5000, -500) for _ in range(rng.randint(0, max(0, n // 5)))]
        data = base + highs + lows
        rng.shuffle(data)
        if rng.random() < 0.5:
            data = [float(v) for v in data]
        result.append(data)
    return result


def make_metadata(values, iterations=2):
    fixture = SimpleNamespace(
        name='t', fullname='t', group=None, param=None, params=None,
        extra_info={}, cprofile_stats=None, has_error=False,
    )
    meta = Metadata(fixture, iterations, {})
    for v in values:
        meta.update(v * iterations)
    return meta


def test_s1_issue_example():
    stats = make_stats(ISSUE_VALUES)
    assert stats.q3 + 1.5 * stats.iqr == 15.5
    assert stats.hd15iqr == 9.0


def test_s1_three_high_outliers():
    stats = make_stats(THREE_OUTLIERS)
    assert stats.iqr_outliers == 3
    assert stats.hd15iqr == 29.0


def test_s1_two_outliers_iqr_zero():
    stats = make_stats([3.0] * 8 + [40.0, 50.0])
    assert stats.iqr == 0
    assert stats.hd15iqr == 3.0


def test_s1_small_sample_six_values():
    stats = make_stats([1.0, 1.0, 1.0, 1.0, 1.0, 100.0])
    assert stats.hd15iqr == 1.0


def test_s1_small_sample_seven_values():
    stats = make_stats([2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 9.0])
    assert stats.hd15iqr == 2.0


def test_s1_negative_values():
    stats = make_stats([v - 50.0 for v in ISSUE_VALUES])
    assert stats.hd15iqr == -41.0


def test_s1_tiny_scale_values():
    values = [v * 1e-6 for v in ISSUE_VALUES]
    stats = make_stats(values)
    assert stats.hd15iqr == values[8]


def test_s1_integer_values():
    stats = make_stats([1, 2, 3, 4, 5, 6, 7, 8, 9, 100])
    assert stats.hd15iqr == 9


def test_s1_duplicates_at_top_within_fence():
    data = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 9.0, 9.0, 100.0, 100.0]
    stats = make_stats(data)
    assert stats.hd15iqr == ref_hd15iqr(data)
    assert stats.hd15iqr < 100.0


@pytest.mark.parametrize('seed', [1, 2, 3])
def test_s1_random_matches_oracle(seed):
    datasets = random_datasets(seed, 150)
    with_high = 0
    for data in datasets:
        stats = make_stats(data)
        fence = stats.q3 + 1.5 * stats.iqr
        expected = max(v for v in data if v <= fence)
        if any(v > fence for v in data):
            with_high += 1
        assert stats.hd15iqr == expected, data
        assert stats.hd15iqr == ref_hd15iqr(data), data
    assert with_high > 10


def test_s2_value_exactly_on_fence_with_outlier():
    data = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 18.5, 100.0]
    stats = make_stats(data)
    assert stats.q3 + 1.5 * stats.iqr == 18.5
    assert stats.iqr_outliers == 1
    assert stats.hd15iqr == 18.5


def test_s2_value_on_fence_shuffled():
    data = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 18.5, 100.0]
    rng = random.Random(7)
    for _ in range(5):
        rng.shuffle(data)
        assert make_stats(list(data)).hd15iqr == 18.5


def test_s2_iqr_zero_equal_to_fence():
    stats = make_stats([5.0, 5.0, 5.0, 5.0, 5.0, 5.0, 5.0, 5.0, 6.0, 7.0])
    assert stats.iqr == 0
    assert stats.hd15iqr == 5.0


def test_s2_on_fence_is_max_without_outlier():
    data = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 18.5, 18.5]
    stats = make_stats(data)
    assert stats.iqr_outliers == 0
    assert stats.hd15iqr == 18.5


@pytest.mark.parametrize('data', [ISSUE_VALUES, THREE_OUTLIERS, [3.0] * 8 + [40.0, 50.0]])
def test_s3_order_independent(data):
    expected = make_stats(sorted(data)).hd15iqr
    rng = random.Random(42)
    values = list(data)
    for _ in range(6):
        rng.shuffle(values)
        assert make_stats(list(values)).hd15iqr == expected
    assert make_stats(sorted(data, reverse=True)).hd15iqr == expected


def test_s3_result_is_recorded_value_random():
    for data in random_datasets(11, 150):
        stats = make_stats(data)
        assert stats.hd15iqr in data


def test_s3_as_dict_first():
    stats = make_stats(ISSUE_VALUES)
    d = stats.as_dict()
    assert d['hd15iqr'] == 9.0
    assert stats.hd15iqr == 9.0


def test_s3_attribute_then_as_dict():
    stats = make_stats(THREE_OUTLIERS)
    assert stats.hd15iqr == 29.0
    assert stats.as_dict()['hd15iqr'] == 29.0


def test_s3_metadata_entry_points():
    meta = make_metadata(ISSUE_VALUES)
    assert meta['hd15iqr'] == 9.0
    assert meta.get('hd15iqr') == 9.0
    assert meta.as_dict()['stats']['hd15iqr'] == 9.0
    assert meta.as_dict(flat=True)['hd15iqr'] == 9.0


def test_s3_metadata_as_dict_first():
    meta = make_metadata(THREE_OUTLIERS)
    assert meta.as_dict(include_data=False)['stats']['hd15iqr'] == 29.0


@pytest.mark.parametrize('value', [7.0, 0.0, -3.5, 1e-9, 12])
def test_s4_single_value(value):
    stats = make_stats([value])
    assert stats.hd15iqr == value
    assert stats.as_dict()['hd15iqr'] == value




def test_s4_only_low_outliers():
    data = [1.0] + [float(v) for v in range(100, 110)]
    stats = make_stats(data)
    assert stats.iqr_outliers == 1
    assert stats.hd15iqr == 109.0
    assert stats.ld15iqr == 100.0


def test_s4_no_outliers_ten_values():
    stats = make_stats([10.0, 9.0, 8.0, 7.0, 6.0, 5.0, 4.0, 3.0, 2.0, 1.0])
    assert stats.hd15iqr == 10.0


def test_s4_random_without_high_outliers_is_max():
    count = 0
    for data in random_datasets(5, 200):
        q1, q3 = ref_quartiles(data)
        if all(v <= q3 + 1.5 * (q3 - q1) for v in data):
            count += 1
            assert make_stats(data).hd15iqr == max(data)
    assert count > 10


def test_s5_issue_example_other_stats():
    stats = make_stats(ISSUE_VALUES)
    assert stats.q1 == 3.0
    assert stats.q3 == 8.0
    assert stats.iqr == 5.0
    assert stats.iqr_outliers == 1
    assert stats.ld15iqr == 1.0
    assert stats.min == 1.0
    assert stats.max == 100.0
    assert stats.rounds == 10


def test_s5_three_outliers_other_stats():
    stats = make_stats(THREE_OUTLIERS)
    assert stats.q1 == 15.25
    assert stats.q3 == 26.75
    assert stats.iqr == 11.5
    assert stats.ld15iqr == 10.0
    assert stats.max == 3000.0


@pytest.mark.parametrize('seed', [21, 22])
def test_s5_random_other_stats_unchanged(seed):
    for data in random_datasets(seed, 120):
        stats = make_stats(data)
        q1, q3 = ref_quartiles(data)
        assert stats.hd15iqr in data
        assert stats.q1 == q1
        assert stats.q3 == q3
        assert stats.iqr == q3 - q1
        assert stats.ld15iqr == ref_ld15iqr(data)
        assert stats.iqr_outliers == ref_iqr_outliers(data)
        assert stats.stddev_outliers == ref_stddev_outliers(data)
        assert stats.outliers == f'{ref_stddev_outliers(data)};{ref_iqr_outliers(data)}'
        assert stats.min == min(data)
        assert stats.max == max(data)
        assert stats.median == statistics.median(data)
        assert stats.rounds == len(data)


def test_s5_as_dict_other_fields():
    data = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 18.5, 100.0]
    d = make_stats(data).as_dict()
    q1, q3 = ref_quartiles(data)
    assert d['q1'] == q1
    assert d['q3'] == q3
    assert d['iqr'] == q3 - q1
    assert d['ld15iqr'] == ref_ld15iqr(data)
    assert d['iqr_outliers'] == ref_iqr_outliers(data)
    assert d['hd15iqr'] == 18.5
    assert d['max'] == 100.0
