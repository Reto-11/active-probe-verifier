import random
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import pytest

from fsrs import Card, Rating, Scheduler, State

NOW = datetime(2024, 1, 1, tzinfo=timezone.utc)


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def fuzz_bounds(base, max_ivl=36500):
    """Reference fuzz window as described in the issue."""
    if base < 3:
        return base, base
    delta = 1.0
    for start, end, factor in ((2.5, 7.0, 0.15), (7.0, 20.0, 0.10), (20.0, float("inf"), 0.05)):
        delta += factor * max(min(float(base), end) - start, 0.0)
    lo = max(2, round(base - delta))
    hi = min(round(base + delta), max_ivl)
    lo = min(lo, hi)
    return lo, hi


def make_card(stability, difficulty=5.0, state=State.Review, step=None, last_review=NOW):
    return Card(
        card_id=1,
        state=state,
        step=step,
        stability=stability,
        difficulty=difficulty,
        last_review=last_review,
    )


def whole_days(card, at):
    delta = card.due - at
    assert delta.seconds == 0 and delta.microseconds == 0, f"non whole-day interval {delta}"
    return delta.days


def base_info(card, rating, at, **kw):
    sch = Scheduler(enable_fuzzing=False, **kw)
    new, _ = sch.review_card(card, rating, at)
    return new, new.due - at


def sample_days(scheduler, card, rating, at, n):
    out = []
    for _ in range(n):
        new, _ = scheduler.review_card(card, rating, at)
        out.append(whole_days(new, at))
    return out


def check_uniform(samples, lo, hi):
    k = hi - lo + 1
    n = len(samples)
    assert min(samples) >= lo and max(samples) <= hi, (min(samples), max(samples), lo, hi)
    counts = {d: 0 for d in range(lo, hi + 1)}
    for s in samples:
        counts[s] += 1
    assert counts[lo] > 0 and counts[hi] > 0, "window end never produced"
    if k <= 25:
        expected = n / k
        for d, c in counts.items():
            assert abs(c - expected) <= 0.3 * expected, (d, c, expected, counts)
    else:
        mid = (lo + hi) / 2
        lower = sum(c for d, c in counts.items() if d < mid)
        upper = sum(c for d, c in counts.items() if d > mid)
        frac = lower / (lower + upper)
        assert 0.45 <= frac <= 0.55, frac
        assert all(c > 0 for c in counts.values()) or k > 60


def n_for(k):
    if k <= 25:
        return max(2000, 400 * k)
    return max(6000, 40 * k)


def run_case(card, rating, at, require_fuzzable=True, **kw):
    base_card, ivl = base_info(card, rating, at, **kw)
    assert base_card.state == State.Review
    assert ivl.seconds == 0 and ivl.microseconds == 0
    base = ivl.days
    if require_fuzzable:
        assert base >= 3
    max_ivl = kw.get("maximum_interval", 36500)
    lo, hi = fuzz_bounds(base, max_ivl)
    random.seed(1234)
    sch = Scheduler(enable_fuzzing=True, **kw)
    samples = sample_days(sch, card, rating, at, n_for(hi - lo + 1))
    check_uniform(samples, lo, hi)
    return base, lo, hi, samples


@lru_cache(maxsize=None)
def find_stability(target):
    s = 0.5
    while s < 5000:
        _, ivl = base_info(make_card(s), Rating.Good, NOW)
        if ivl.days == target:
            return s
        s *= 1.002
    raise AssertionError(f"no stability for {target}")


# --------------------------------------------------------------------------
# reported case
# --------------------------------------------------------------------------
def test_issue_example_window_and_uniform():
    random.seed(7)
    card = make_card(10.0)
    sch = Scheduler()
    base, lo, hi, samples = run_case(card, Rating.Good, NOW)
    assert (lo, hi) == (8, 12)
    assert set(samples) == {8, 9, 10, 11, 12}


def test_issue_example_never_13_or_below_8():
    random.seed(8)
    card = make_card(10.0)
    sch = Scheduler()
    days = sample_days(sch, card, Rating.Good, NOW, 5000)
    assert 13 not in days
    assert min(days) >= 8 and max(days) <= 12


def test_endpoints_as_likely_as_middle_for_ten_days():
    random.seed(9)
    sch = Scheduler()
    days = sample_days(sch, make_card(10.0), Rating.Good, NOW, 10000)
    for d in (8, 12):
        frac = days.count(d) / len(days)
        assert 0.17 <= frac <= 0.23, (d, frac)


@pytest.mark.parametrize("target,window", [(3, (2, 4)), (10, (8, 12)), (100, (93, 107))])
def test_documented_windows(target, window):
    s = find_stability(target)
    base, lo, hi, samples = run_case(make_card(s), Rating.Good, NOW)
    assert base == target
    assert (lo, hi) == window
    assert set(samples) == set(range(window[0], window[1] + 1))


# --------------------------------------------------------------------------
# variations of interval size
# --------------------------------------------------------------------------
@pytest.mark.parametrize("stability", [3.0, 4.0, 5.0, 6.5, 8.0, 15.0, 25.0, 50.0, 200.0, 365.0, 1000.0])
def test_window_and_uniformity_across_sizes(stability):
    random.seed(int(stability * 10))
    run_case(make_card(stability), Rating.Good, NOW, require_fuzzable=False)


@pytest.mark.parametrize("stability", [20.0, 60.0, 500.0])
def test_window_with_late_review(stability):
    at = NOW + timedelta(days=int(stability))
    random.seed(5)
    run_case(make_card(stability), Rating.Good, at)


def test_large_interval_never_exceeds_window():
    random.seed(11)
    card = make_card(5000.0)
    base, ivl = base_info(card, Rating.Good, NOW)[1].days, None
    lo, hi = fuzz_bounds(base)
    sch = Scheduler()
    days = sample_days(sch, card, Rating.Good, NOW, 3000)
    assert min(days) >= lo and max(days) <= hi
    assert hi <= 36500


# --------------------------------------------------------------------------
# ratings and previous states
# --------------------------------------------------------------------------
@pytest.mark.parametrize("rating", [Rating.Hard, Rating.Good, Rating.Easy])
def test_review_state_ratings(rating):
    random.seed(21)
    at = NOW + timedelta(days=30)
    run_case(make_card(30.0), rating, at)


def test_review_again_without_relearning_steps():
    random.seed(22)
    at = NOW + timedelta(days=60)
    base_card, ivl = base_info(make_card(60.0), Rating.Again, at, relearning_steps=())
    assert base_card.state == State.Review
    run_case(make_card(60.0), Rating.Again, at, require_fuzzable=False, relearning_steps=())


@pytest.mark.parametrize("rating", [Rating.Good, Rating.Easy])
def test_learning_to_review_last_step(rating):
    random.seed(23)
    card = make_card(5.0, state=State.Learning, step=1)
    at = NOW + timedelta(days=5)
    run_case(card, rating, at)


def test_learning_easy_from_first_step():
    random.seed(24)
    card = make_card(8.0, state=State.Learning, step=0)
    run_case(card, Rating.Easy, NOW + timedelta(days=8))


def test_learning_with_no_learning_steps():
    random.seed(25)
    card = make_card(20.0, state=State.Learning, step=0)
    run_case(card, Rating.Good, NOW + timedelta(days=20), learning_steps=())


@pytest.mark.parametrize("rating", [Rating.Good, Rating.Easy])
def test_relearning_graduates_to_review(rating):
    random.seed(26)
    card = make_card(20.0, difficulty=6.0, state=State.Relearning, step=0)
    run_case(card, rating, NOW + timedelta(days=20))


def test_relearning_with_no_relearning_steps():
    random.seed(27)
    card = make_card(20.0, difficulty=6.0, state=State.Relearning, step=0)
    run_case(card, Rating.Good, NOW + timedelta(days=20), relearning_steps=())


def test_new_card_easy_graduates_with_fuzz():
    random.seed(28)
    card = Card(card_id=1)
    base_card, ivl = base_info(card, Rating.Easy, NOW)
    assert base_card.state == State.Review
    lo, hi = fuzz_bounds(ivl.days)
    sch = Scheduler()
    days = sample_days(sch, card, Rating.Easy, NOW, n_for(hi - lo + 1))
    check_uniform(days, lo, hi)


# --------------------------------------------------------------------------
# maximum_interval
# --------------------------------------------------------------------------
def test_max_interval_ten_gives_8_9_10_equally():
    random.seed(31)
    sch = Scheduler(maximum_interval=10)
    days = sample_days(sch, make_card(10.0), Rating.Good, NOW, 6000)
    assert set(days) == {8, 9, 10}
    for d in (8, 9, 10):
        assert 1600 <= days.count(d) <= 2400, days.count(d)


@pytest.mark.parametrize(
    "stability,max_ivl",
    [(10.0, 10), (100.0, 10), (10.0, 3), (10.0, 4), (50.0, 40), (200.0, 150), (30.0, 100)],
)
def test_max_interval_clips_window(stability, max_ivl):
    random.seed(32)
    base, lo, hi, samples = run_case(
        make_card(stability), Rating.Good, NOW, require_fuzzable=False, maximum_interval=max_ivl
    )
    assert base <= max_ivl
    assert max(samples) <= max_ivl


def test_max_interval_three_gives_2_or_3():
    random.seed(33)
    sch = Scheduler(maximum_interval=3)
    days = sample_days(sch, make_card(10.0), Rating.Good, NOW, 3000)
    assert set(days) == {2, 3}
    assert 1200 <= days.count(2) <= 1800


def test_max_interval_two_not_fuzzed():
    random.seed(34)
    sch = Scheduler(maximum_interval=2)
    days = sample_days(sch, make_card(10.0), Rating.Good, NOW, 300)
    assert set(days) == {2}


# --------------------------------------------------------------------------
# what must stay unchanged
# --------------------------------------------------------------------------
def test_short_intervals_not_fuzzed():
    random.seed(41)
    seen_short = False
    for s in (0.3, 0.5, 0.8, 1.0, 1.5, 2.0):
        card = make_card(s)
        _, ivl = base_info(card, Rating.Good, NOW)
        if ivl.days <= 2:
            seen_short = True
            sch = Scheduler()
            days = sample_days(sch, card, Rating.Good, NOW, 200)
            assert set(days) == {ivl.days}
    assert seen_short


def test_one_and_two_day_intervals_exact():
    random.seed(42)
    found = set()
    s = 0.2
    while s < 4 and found != {1, 2}:
        card = make_card(s)
        _, ivl = base_info(card, Rating.Good, NOW)
        if ivl.days in (1, 2) and ivl.days not in found:
            found.add(ivl.days)
            days = sample_days(Scheduler(), card, Rating.Good, NOW, 200)
            assert set(days) == {ivl.days}
        s *= 1.01
    assert found == {1, 2}


def test_learning_steps_not_fuzzed():
    random.seed(43)
    sch = Scheduler()
    card = Card(card_id=1)
    for _ in range(100):
        new, _ = sch.review_card(card, Rating.Again, NOW)
        assert new.state == State.Learning
        assert new.due - NOW == timedelta(minutes=1)
        new, _ = sch.review_card(card, Rating.Good, NOW)
        assert new.state == State.Learning
        assert new.due - NOW == timedelta(minutes=10)


def test_relearning_steps_not_fuzzed():
    random.seed(44)
    sch = Scheduler()
    at = NOW + timedelta(days=10)
    for _ in range(100):
        new, _ = sch.review_card(make_card(10.0), Rating.Again, at)
        assert new.state == State.Relearning
        assert new.due - at == timedelta(minutes=10)


def test_fuzzing_disabled_is_deterministic():
    sch = Scheduler(enable_fuzzing=False)
    card = make_card(10.0)
    results = {sch.review_card(card, Rating.Good, NOW)[0].due for _ in range(50)}
    assert len(results) == 1
    assert (results.pop() - NOW).days == 10


@pytest.mark.parametrize("rating", [Rating.Again, Rating.Hard, Rating.Good, Rating.Easy])
def test_fuzz_only_changes_due(rating):
    random.seed(45)
    at = NOW + timedelta(days=10)
    card = make_card(10.0)
    ref, ref_log = Scheduler(enable_fuzzing=False).review_card(card, rating, at)
    sch = Scheduler(enable_fuzzing=True)
    for _ in range(50):
        new, log = sch.review_card(card, rating, at)
        assert new.state == ref.state
        assert new.step == ref.step
        assert new.stability == ref.stability
        assert new.difficulty == ref.difficulty
        assert new.last_review == ref.last_review == at
        assert new.card_id == ref.card_id
        assert log.rating == ref_log.rating
        assert log.review_datetime == ref_log.review_datetime


def test_input_card_not_mutated():
    random.seed(46)
    card = make_card(10.0)
    before = (card.state, card.step, card.stability, card.difficulty, card.due, card.last_review)
    Scheduler().review_card(card, Rating.Good, NOW)
    after = (card.state, card.step, card.stability, card.difficulty, card.due, card.last_review)
    assert before == after


def test_review_log_unchanged_by_fuzz():
    random.seed(47)
    _, log = Scheduler().review_card(make_card(10.0), Rating.Good, NOW, 1234)
    assert log.review_duration == 1234
    assert log.review_datetime == NOW
    assert log.rating == Rating.Good


# --------------------------------------------------------------------------
# seeding
# --------------------------------------------------------------------------
def test_seed_reproduces_due_dates():
    sch = Scheduler()
    card = make_card(30.0)

    def run():
        out = []
        for _ in range(40):
            out.append(sch.review_card(card, Rating.Good, NOW)[0].due)
        return out

    random.seed(2024)
    a = run()
    random.seed(2024)
    b = run()
    assert a == b
    assert len(set(a)) > 1


def test_different_seeds_differ():
    sch = Scheduler()
    card = make_card(30.0)
    random.seed(1)
    a = [sch.review_card(card, Rating.Good, NOW)[0].due for _ in range(40)]
    random.seed(2)
    b = [sch.review_card(card, Rating.Good, NOW)[0].due for _ in range(40)]
    assert a != b


# --------------------------------------------------------------------------
# reschedule_card
# --------------------------------------------------------------------------
def _logs():
    from fsrs import ReviewLog

    times = [NOW, NOW + timedelta(days=8), NOW + timedelta(days=30)]
    ratings = [Rating.Easy, Rating.Good, Rating.Good]
    return [
        ReviewLog(card_id=1, rating=r, review_datetime=t, review_duration=None)
        for r, t in zip(ratings, times)
    ], times[-1]


def test_reschedule_card_window_and_spread():
    logs, last = _logs()
    ref = Scheduler(enable_fuzzing=False).reschedule_card(Card(card_id=1), logs)
    assert ref.state == State.Review
    base = (ref.due - last).days
    assert base >= 3
    lo, hi = fuzz_bounds(base)
    random.seed(51)
    sch = Scheduler()
    days = []
    for _ in range(max(2000, 400 * (hi - lo + 1))):
        c = sch.reschedule_card(Card(card_id=1), logs)
        assert c.state == State.Review
        days.append(whole_days(c, last))
    check_uniform(days, lo, hi)


def test_reschedule_card_keeps_memory_state():
    logs, last = _logs()
    ref = Scheduler(enable_fuzzing=False).reschedule_card(Card(card_id=1), logs)
    random.seed(52)
    c = Scheduler().reschedule_card(Card(card_id=1), logs)
    assert c.stability == ref.stability
    assert c.difficulty == ref.difficulty
    assert c.state == ref.state
    assert c.last_review == ref.last_review


def test_reschedule_card_seed_reproducible():
    logs, _ = _logs()
    sch = Scheduler()
    random.seed(53)
    a = [sch.reschedule_card(Card(card_id=1), logs).due for _ in range(20)]
    random.seed(53)
    b = [sch.reschedule_card(Card(card_id=1), logs).due for _ in range(20)]
    assert a == b
