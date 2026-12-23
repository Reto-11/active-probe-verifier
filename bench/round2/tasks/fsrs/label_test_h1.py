import random
from collections import Counter
from datetime import datetime, timedelta, timezone

from fsrs import Card, Rating, Scheduler, State

NOW = datetime(2024, 1, 1, tzinfo=timezone.utc)


def window(days):
    reach = (
        1.0
        + 0.15 * max(min(days, 7.0) - 2.5, 0.0)
        + 0.10 * max(min(days, 20.0) - 7.0, 0.0)
        + 0.05 * max(days - 20.0, 0.0)
    )
    return round(days - reach), round(days + reach)


def test_s4_relearning_without_relearning_steps_spreads_evenly():
    card = Card(card_id=1, state=State.Relearning, step=0, stability=15.0, difficulty=5.0, last_review=NOW)
    exact, _ = Scheduler(enable_fuzzing=False, relearning_steps=()).review_card(card, Rating.Good, NOW)
    assert exact.state == State.Review
    base = (exact.due - NOW).days
    assert base >= 3
    first, last = window(base)
    random.seed(99)
    scheduler = Scheduler(relearning_steps=())
    per_day = 500
    counts = Counter()
    for _ in range(per_day * (last - first + 1)):
        new, _ = scheduler.review_card(card, Rating.Good, NOW)
        assert new.state == State.Review
        delta = new.due - NOW
        assert delta == timedelta(days=delta.days)
        counts[delta.days] += 1
    assert set(counts) == set(range(first, last + 1)), sorted(counts.items())
    for day in range(first, last + 1):
        assert abs(counts[day] - per_day) < 0.3 * per_day, (day, sorted(counts.items()))
