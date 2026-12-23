# Fuzzed review intervals are unevenly spread and can land outside the fuzz window

With `enable_fuzzing=True`, the day a review card comes due is not spread evenly, and sometimes it is a day that should not be possible at all.

```python
from collections import Counter
from datetime import datetime, timezone
from fsrs import Card, Rating, Scheduler, State

now = datetime(2024, 1, 1, tzinfo=timezone.utc)
card = Card(card_id=1, state=State.Review, stability=10.0, difficulty=5.0, last_review=now)
scheduler = Scheduler()  # without fuzzing this review gives exactly 10 days
days = Counter(
    (scheduler.review_card(card, Rating.Good, now)[0].due - now).days for _ in range(10000)
)
print(sorted(days.items()))
```

The window for a 10-day interval is 8 to 12 days. I get 13 days about 10% of the time, 8 days about 10% of the time, and 9, 10, 11 and 12 about 20% each.

**Expected:** whenever a review leaves a card in the Review state and its interval is fuzzed, the new interval is a whole number of days inside the fuzz window, and every day of the window, first and last included, is equally likely. This applies whichever rating or previous state led there, and also to `reschedule_card`.

The window itself is fine and should stay as it is. It reaches the same distance either side of the unfuzzed interval: 1 day, plus 15% of the part of the interval between 2.5 and 7 days, 10% of the part between 7 and 20 days, and 5% of the part above 20 days. Both ends are then rounded to the nearest whole day. So 3 days gives 2 to 4, and 100 days gives 93 to 107.

`maximum_interval` limits the unfuzzed interval first, and any days of the window beyond it are then dropped. The days that remain are again equally likely: 10 days with `maximum_interval=10` should give 8, 9 and 10 a third of the time each.

Everything else should stay the same. Unfuzzed intervals of 1 or 2 days are not fuzzed, nor are learning and relearning steps, nor anything when `enable_fuzzing=False`. Fuzzing affects only the due date, not the card's state, stability or difficulty. Calling `random.seed(...)` with the same value before the same reviews must still reproduce the same due dates.
