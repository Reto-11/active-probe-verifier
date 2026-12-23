import random
from datetime import datetime, timezone

from fsrs import Card, Rating, Scheduler, State

NOW = datetime(2024, 1, 1, tzinfo=timezone.utc)


def test_ten_day_interval_stays_in_fuzz_window():
    random.seed(42)
    scheduler = Scheduler()
    card = Card(
        card_id=1,
        state=State.Review,
        stability=10.0,
        difficulty=5.0,
        last_review=NOW,
    )

    days = {
        (scheduler.review_card(card, Rating.Good, NOW)[0].due - NOW).days
        for _ in range(2000)
    }

    assert days == {8, 9, 10, 11, 12}
