import random
from collections import Counter
from datetime import datetime, timedelta, timezone

import pytest

from fsrs import Card, Rating, ReviewLog, Scheduler, State

NOW = datetime(2024, 1, 1, tzinfo=timezone.utc)
PER_DAY = 1000


@pytest.fixture(autouse=True)
def _seed():
    random.seed(20240101)


def make_card(state=State.Review, stability=10.0, step=None, days_ago=0):
    return Card(
        card_id=1,
        state=state,
        step=step,
        stability=stability,
        difficulty=5.0,
        last_review=NOW - timedelta(days=days_ago),
    )


def new_card():
    return Card(card_id=1)


def review_interval(scheduler, card, rating=Rating.Good):
    reviewed, _ = scheduler.review_card(card, rating, NOW)
    return reviewed.due - NOW


def whole_days(interval):
    assert interval == timedelta(days=interval.days)
    return interval.days


def window(days):
    reach = (
        1.0
        + 0.15 * max(min(days, 7.0) - 2.5, 0.0)
        + 0.10 * max(min(days, 20.0) - 7.0, 0.0)
        + 0.05 * max(days - 20.0, 0.0)
    )
    return round(days - reach), round(days + reach)


def assert_even(draw, first, last):
    size = last - first + 1
    counts = Counter(whole_days(draw()) for _ in range(PER_DAY * size))
    assert set(counts) == set(range(first, last + 1))
    for day, count in counts.items():
        assert abs(count - PER_DAY) < 0.25 * PER_DAY, (day, count)


@pytest.mark.parametrize(
    "days, first, last",
    [
        (3, 2, 4),
        (4, 3, 5),
        (7, 5, 9),
        (10, 8, 12),
        (20, 17, 23),
        (30, 27, 33),
        (50, 46, 54),
        (100, 93, 107),
        (365, 345, 385),
    ],
)
def test_s1_every_day_equally_likely(days, first, last):
    card = make_card(stability=float(days))
    assert review_interval(Scheduler(enable_fuzzing=False), card) == timedelta(
        days=days
    )
    scheduler = Scheduler()
    assert_even(lambda: review_interval(scheduler, card), first, last)


@pytest.mark.parametrize(
    "days, first, last",
    [(5, 4, 6), (6, 4, 8), (14, 12, 16), (21, 18, 24), (200, 188, 212)],
)
def test_s2_window_is_unchanged(days, first, last):
    card = make_card(stability=float(days))
    scheduler = Scheduler()
    draws = 200 * (last - first + 1)
    seen = {whole_days(review_interval(scheduler, card)) for _ in range(draws)}
    assert seen == set(range(first, last + 1))


@pytest.mark.parametrize(
    "days, maximum, first, last",
    [
        (3, 3, 2, 3),
        (10, 10, 8, 10),
        (10, 11, 8, 11),
        (10, 12, 8, 12),
        (100, 100, 93, 100),
        (500, 30, 27, 30),
    ],
)
def test_s3_maximum_interval_cuts_window_evenly(days, maximum, first, last):
    card = make_card(stability=float(days))
    scheduler = Scheduler(maximum_interval=maximum)
    assert_even(lambda: review_interval(scheduler, card), first, last)


@pytest.mark.parametrize(
    "options, card_options, rating",
    [
        ({}, {"stability": 20.0, "days_ago": 20}, Rating.Hard),
        ({}, {"stability": 20.0, "days_ago": 20}, Rating.Good),
        ({}, {"stability": 20.0, "days_ago": 20}, Rating.Easy),
        (
            {"relearning_steps": ()},
            {"stability": 500.0, "days_ago": 500},
            Rating.Again,
        ),
        ({}, {"state": State.Learning, "step": 1}, Rating.Good),
        ({}, {"state": State.Learning, "step": 0}, Rating.Easy),
        ({"learning_steps": ()}, {"state": State.Learning, "step": 0}, Rating.Good),
        ({}, {"state": State.Relearning, "step": 0}, Rating.Good),
        ({}, {"state": State.Relearning, "step": 0}, Rating.Easy),
    ],
)
def test_s4_even_for_every_route_to_review(options, card_options, rating):
    card = make_card(**card_options)
    exact = Scheduler(enable_fuzzing=False, **options)
    base = whole_days(review_interval(exact, card, rating))
    assert base >= 3
    scheduler = Scheduler(**options)
    assert_even(lambda: review_interval(scheduler, card, rating), *window(base))


def test_s4_even_for_reschedule_card():
    log = ReviewLog(
        card_id=1, rating=Rating.Easy, review_datetime=NOW, review_duration=None
    )
    card = new_card()
    exact = Scheduler(enable_fuzzing=False)
    base = whole_days(exact.reschedule_card(card, [log]).due - NOW)
    assert base >= 3
    scheduler = Scheduler()
    assert_even(
        lambda: scheduler.reschedule_card(card, [log]).due - NOW, *window(base)
    )


@pytest.mark.parametrize("days", [1, 2])
def test_s5_short_intervals_are_not_fuzzed(days):
    parameters = list(Scheduler().parameters)
    parameters[2] = float(days)
    scheduler = Scheduler(parameters=parameters, learning_steps=())
    card = new_card()
    seen = {review_interval(scheduler, card) for _ in range(300)}
    assert seen == {timedelta(days=days)}


@pytest.mark.parametrize("days", [3, 10, 100])
def test_s5_disabled_fuzzing_is_exact(days):
    scheduler = Scheduler(enable_fuzzing=False)
    card = make_card(stability=float(days))
    seen = {review_interval(scheduler, card) for _ in range(300)}
    assert seen == {timedelta(days=days)}


def test_s5_steps_are_not_fuzzed():
    scheduler = Scheduler(
        learning_steps=(timedelta(minutes=1), timedelta(days=10)),
        relearning_steps=(timedelta(days=20),),
    )
    for _ in range(200):
        assert review_interval(scheduler, new_card(), Rating.Again) == timedelta(
            minutes=1
        )
        assert review_interval(scheduler, new_card(), Rating.Good) == timedelta(days=10)
        assert review_interval(scheduler, make_card(), Rating.Again) == timedelta(
            days=20
        )


@pytest.mark.parametrize("rating", [Rating.Hard, Rating.Good, Rating.Easy])
def test_s5_fuzzing_changes_only_the_due_date(rating):
    card = make_card(stability=20.0, days_ago=20)
    exact, _ = Scheduler(enable_fuzzing=False).review_card(card, rating, NOW)
    scheduler = Scheduler()
    for _ in range(50):
        fuzzed, _ = scheduler.review_card(card, rating, NOW)
        assert fuzzed.state == exact.state == State.Review
        assert fuzzed.stability == exact.stability
        assert fuzzed.difficulty == exact.difficulty


def test_s6_same_seed_reproduces_due_dates():
    scheduler = Scheduler()
    card = make_card(stability=100.0)

    def run():
        random.seed(7)
        return [scheduler.review_card(card, Rating.Good, NOW)[0].due for _ in range(100)]

    first = run()
    assert len(set(first)) > 1
    assert run() == first
