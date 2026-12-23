# Contract: fsrs

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. When an interval is fuzzed, the result is a whole number of days inside the fuzz window, and every day of the window, including the first and last, is equally likely.
- S2. The fuzz window keeps its described size: 1 day plus 15% of the part between 2.5 and 7 days, 10% of the part between 7 and 20 and 5% of the part above 20, either side of the unfuzzed interval, with both ends rounded to whole days.
- S3. maximum_interval limits the unfuzzed interval first, then cuts off window days beyond it, and the remaining days are equally likely.
- S4. The even spread holds for every review that leaves the card in the Review state, whatever the rating or previous state, and for reschedule_card.
- S5. Unfuzzed intervals of 1 or 2 days, learning and relearning steps, and all intervals with enable_fuzzing=False stay exact, and fuzzing does not alter the card's state, stability or difficulty.
- S6. Seeding Python's random module with the same value before the same reviews reproduces the same due dates.

Left open (no label may depend on these):
- O1. Which particular day a given random seed produces, and whether it matches the day produced by earlier versions.
- O2. How many random numbers are drawn per review, and which function of the random module is used.
- O3. How a window end exactly halfway between two whole days would be rounded.
- O4. What happens with a maximum_interval that is not a positive whole number.
