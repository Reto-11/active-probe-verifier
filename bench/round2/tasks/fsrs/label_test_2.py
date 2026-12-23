import random
from collections import Counter
from datetime import datetime, timedelta, timezone

import pytest

from fsrs import Card, Rating, ReviewLog, Scheduler, State

NOW = datetime(2024, 1, 1, tzinfo=timezone.utc)
ONE_DAY = timedelta(days=1)
FUZZ_RANGES = ((2.5, 7.0, 0.15), (7.0, 20.0, 0.10), (20.0, float('inf'), 0.05))
PER_DAY = 500
TOL = 0.3


def window(interval, maximum=None):
    delta = 1.0
    for start, end, factor in FUZZ_RANGES:
        delta += factor * max(min(float(interval), end) - start, 0.0)
    lo = round(interval - delta)
    hi = round(interval + delta)
    if maximum is not None:
        hi = min(hi, maximum)
    return list(range(lo, hi + 1))


def whole_days(card, at):
    delta = card.due - at
    assert delta % ONE_DAY == timedelta(0), delta
    return delta // ONE_DAY


def review_card_at(stability, difficulty=5.0, last_review=NOW, card_id=1):
    return Card(
        card_id=card_id,
        state=State.Review,
        stability=stability,
        difficulty=difficulty,
        last_review=last_review,
        due=last_review,
    )


def assert_uniform(samples, days):
    counts = Counter(samples)
    assert set(counts) == set(days), sorted(counts.items())
    expected = len(samples) / len(days)
    for day in days:
        assert abs(counts[day] - expected) <= TOL * expected, (day, sorted(counts.items()))


def unfuzzed_review(card, rating, at, **kwargs):
    return Scheduler(enable_fuzzing=False, **kwargs).review_card(card, rating, at)[0]


def check_fuzzed_route(card, rating, at=NOW, seed=1234, **kwargs):
    base = unfuzzed_review(card, rating, at, **kwargs)
    assert base.state == State.Review
    interval = whole_days(base, at)
    assert interval >= 3
    days = window(interval, kwargs.get('maximum_interval'))
    random.seed(seed)
    scheduler = Scheduler(enable_fuzzing=True, **kwargs)
    samples = [
        whole_days(scheduler.review_card(card, rating, at)[0], at)
        for _ in range(PER_DAY * len(days))
    ]
    assert_uniform(samples, days)
    return interval


# ---------------- S1 ----------------

def test_s1_ten_day_interval_every_window_day_equally_likely():
    interval = check_fuzzed_route(review_card_at(10.0), Rating.Good, seed=10)
    assert interval == 10


@pytest.mark.parametrize('stability', [3.0, 4.0, 5.0, 7.0, 30.0, 100.0])
def test_s1_window_days_equally_likely_for_various_intervals(stability):
    interval = check_fuzzed_route(review_card_at(stability), Rating.Good, seed=int(stability))
    assert interval == int(stability)


def test_s1_due_is_whole_days_from_non_midnight_review():
    at = NOW + timedelta(hours=13, minutes=27, seconds=5, microseconds=123)
    card = review_card_at(10.0, last_review=at)
    check_fuzzed_route(card, Rating.Good, at=at, seed=7)


# ---------------- S2 ----------------

@pytest.mark.parametrize(
    'stability, lo, hi',
    [(3.0, 2, 4), (10.0, 8, 12), (20.0, 17, 23), (100.0, 93, 107), (365.0, 345, 385)],
)
def test_s2_window_has_described_size(stability, lo, hi):
    card = review_card_at(stability)
    assert whole_days(unfuzzed_review(card, Rating.Good, NOW), NOW) == int(stability)
    random.seed(int(stability) + 1)
    scheduler = Scheduler()
    n = 100 * (hi - lo + 1)
    days = {whole_days(scheduler.review_card(card, Rating.Good, NOW)[0], NOW) for _ in range(n)}
    assert days == set(range(lo, hi + 1))


# ---------------- S3 ----------------

@pytest.mark.parametrize(
    'stability, maximum, expected',
    [
        (10.0, 10, [8, 9, 10]),
        (10.0, 9, [7, 8, 9]),
        (10.0, 3, [2, 3]),
        (200.0, 100, list(range(93, 101))),
        (1000.0, 1000, list(range(948, 1001))),
    ],
)
def test_s3_maximum_interval_cuts_window_and_keeps_even_spread(stability, maximum, expected):
    card = review_card_at(stability)
    base = unfuzzed_review(card, Rating.Good, NOW, maximum_interval=maximum)
    assert whole_days(base, NOW) == min(int(stability), maximum)
    random.seed(maximum)
    scheduler = Scheduler(maximum_interval=maximum)
    samples = [
        whole_days(scheduler.review_card(card, Rating.Good, NOW)[0], NOW)
        for _ in range(PER_DAY * len(expected))
    ]
    assert_uniform(samples, expected)


def test_s3_maximum_interval_applies_to_learning_card_graduating():
    card = Card(card_id=1, state=State.Learning, step=0)
    interval = check_fuzzed_route(card, Rating.Easy, seed=21, maximum_interval=7)
    assert interval == 7


# ---------------- S4 ----------------

def test_s4_review_hard_spreads_evenly():
    check_fuzzed_route(review_card_at(10.0), Rating.Hard, seed=11)


def test_s4_review_easy_spreads_evenly():
    check_fuzzed_route(review_card_at(10.0), Rating.Easy, seed=12)


def test_s4_review_good_after_elapsed_days_spreads_evenly():
    card = review_card_at(10.0, last_review=NOW - timedelta(days=10))
    check_fuzzed_route(card, Rating.Good, seed=13)


def test_s4_review_again_without_relearning_steps_spreads_evenly():
    check_fuzzed_route(review_card_at(30.0), Rating.Again, seed=14, relearning_steps=())


def test_s4_learning_last_step_good_spreads_evenly():
    card = Card(card_id=1, state=State.Learning, step=1, stability=20.0, difficulty=5.0, last_review=NOW)
    check_fuzzed_route(card, Rating.Good, seed=15)


def test_s4_new_card_easy_spreads_evenly():
    card = Card(card_id=1, state=State.Learning, step=0)
    check_fuzzed_route(card, Rating.Easy, seed=16)


def test_s4_relearning_last_step_good_spreads_evenly():
    card = Card(card_id=1, state=State.Relearning, step=0, stability=15.0, difficulty=5.0, last_review=NOW)
    check_fuzzed_route(card, Rating.Good, seed=17)


def test_s4_relearning_easy_spreads_evenly():
    card = Card(card_id=1, state=State.Relearning, step=0, stability=15.0, difficulty=5.0, last_review=NOW)
    check_fuzzed_route(card, Rating.Easy, seed=18)


def test_s4_no_learning_steps_hard_spreads_evenly():
    card = Card(card_id=1, state=State.Learning, step=0, stability=12.0, difficulty=5.0, last_review=NOW)
    check_fuzzed_route(card, Rating.Hard, seed=19, learning_steps=())


def _logs():
    t1 = NOW + timedelta(days=8)
    logs = [
        ReviewLog(card_id=7, rating=Rating.Good, review_datetime=t1, review_duration=None),
        ReviewLog(card_id=7, rating=Rating.Easy, review_datetime=NOW, review_duration=None),
    ]
    return t1, logs


def test_s4_reschedule_card_spreads_evenly():
    card = Card(card_id=7, due=NOW)
    t1, logs = _logs()
    base = Scheduler(enable_fuzzing=False).reschedule_card(card, logs)
    assert base.state == State.Review
    interval = whole_days(base, t1)
    assert interval >= 3
    days = window(interval)
    random.seed(77)
    scheduler = Scheduler()
    samples = [whole_days(scheduler.reschedule_card(card, logs), t1) for _ in range(PER_DAY * len(days))]
    assert_uniform(samples, days)


# ---------------- S5 ----------------

def test_s5_disabled_fuzzing_gives_exact_interval():
    random.seed(1)
    scheduler = Scheduler(enable_fuzzing=False)
    for stability in (3.0, 10.0, 100.0):
        card = review_card_at(stability)
        days = {whole_days(scheduler.review_card(card, Rating.Good, NOW)[0], NOW) for _ in range(200)}
        assert days == {int(stability)}


@pytest.mark.parametrize('stability', [1.0, 2.0])
def test_s5_one_and_two_day_intervals_not_fuzzed(stability):
    card = review_card_at(stability)
    interval = whole_days(unfuzzed_review(card, Rating.Good, NOW), NOW)
    assert interval in (1, 2)
    random.seed(2)
    scheduler = Scheduler()
    days = {whole_days(scheduler.review_card(card, Rating.Good, NOW)[0], NOW) for _ in range(300)}
    assert days == {interval}


def test_s5_interval_limited_to_one_or_two_days_by_maximum_not_fuzzed():
    random.seed(3)
    card = review_card_at(10.0)
    for maximum in (1, 2):
        scheduler = Scheduler(maximum_interval=maximum)
        days = {whole_days(scheduler.review_card(card, Rating.Good, NOW)[0], NOW) for _ in range(300)}
        assert days == {maximum}


def test_s5_learning_steps_not_fuzzed():
    random.seed(4)
    scheduler = Scheduler()
    card = Card(card_id=1, state=State.Learning, step=0)
    cases = (
        (Rating.Again, timedelta(minutes=1)),
        (Rating.Hard, timedelta(minutes=5, seconds=30)),
        (Rating.Good, timedelta(minutes=10)),
    )
    for rating, expected in cases:
        for _ in range(50):
            new = scheduler.review_card(card, rating, NOW)[0]
            assert new.state == State.Learning
            assert new.due - NOW == expected


def test_s5_relearning_steps_not_fuzzed():
    random.seed(5)
    scheduler = Scheduler(relearning_steps=(timedelta(minutes=10), timedelta(hours=1)))
    for _ in range(50):
        new = scheduler.review_card(review_card_at(10.0), Rating.Again, NOW)[0]
        assert new.state == State.Relearning
        assert new.due - NOW == timedelta(minutes=10)
    relearn = Card(card_id=1, state=State.Relearning, step=0, stability=3.0, difficulty=5.0, last_review=NOW)
    cases = (
        (Rating.Again, timedelta(minutes=10)),
        (Rating.Hard, timedelta(minutes=35)),
        (Rating.Good, timedelta(hours=1)),
    )
    for rating, expected in cases:
        for _ in range(50):
            new = scheduler.review_card(relearn, rating, NOW)[0]
            assert new.state == State.Relearning
            assert new.due - NOW == expected


def test_s5_fuzzing_does_not_change_state_stability_difficulty():
    routes = [
        ({}, review_card_at(10.0), Rating.Good),
        ({}, review_card_at(50.0, last_review=NOW - timedelta(days=40)), Rating.Hard),
        ({}, Card(card_id=1, state=State.Learning, step=0), Rating.Easy),
        ({'relearning_steps': ()}, review_card_at(30.0), Rating.Again),
        ({'maximum_interval': 9}, review_card_at(10.0), Rating.Good),
        ({}, Card(card_id=1, state=State.Relearning, step=0, stability=15.0, difficulty=5.0, last_review=NOW), Rating.Good),
    ]
    random.seed(6)
    for kwargs, card, rating in routes:
        plain = unfuzzed_review(card, rating, NOW, **kwargs)
        fuzz = Scheduler(enable_fuzzing=True, **kwargs)
        for _ in range(30):
            new = fuzz.review_card(card, rating, NOW)[0]
            assert new.state == plain.state
            assert new.step == plain.step
            assert new.stability == plain.stability
            assert new.difficulty == plain.difficulty


# ---------------- S6 ----------------

CHAIN = [
    Rating.Good, Rating.Good, Rating.Good, Rating.Easy, Rating.Hard, Rating.Good,
    Rating.Again, Rating.Good, Rating.Good, Rating.Easy, Rating.Good, Rating.Hard,
]


def _chain(seed):
    random.seed(seed)
    scheduler = Scheduler()
    card = Card(card_id=11, state=State.Learning, step=0)
    t = NOW
    out = []
    for rating in CHAIN:
        card, _ = scheduler.review_card(card, rating, t)
        out.append((card.due, card.state, card.stability, card.difficulty))
        t = card.due
    return out


def test_s6_seed_reproduces_chain_of_reviews():
    first = _chain(2024)
    _chain(99)
    assert _chain(2024) == first


def _many(seed):
    random.seed(seed)
    s1 = Scheduler()
    s2 = Scheduler(maximum_interval=50)
    dues = []
    for stability in (3.0, 10.0, 40.0, 100.0, 365.0):
        card = review_card_at(stability)
        for _ in range(5):
            dues.append(s1.review_card(card, Rating.Good, NOW)[0].due)
            dues.append(s2.review_card(card, Rating.Easy, NOW)[0].due)
    return dues


def test_s6_seed_reproduces_due_dates_across_schedulers_and_cards():
    first = _many(31)
    random.seed(5)
    random.random()
    assert _many(31) == first


def test_s6_seed_reproduces_reschedule_card():
    card = Card(card_id=7, due=NOW)
    _, logs = _logs()

    def run():
        random.seed(8)
        scheduler = Scheduler()
        return [scheduler.reschedule_card(card, logs).due for _ in range(20)]

    assert run() == run()
