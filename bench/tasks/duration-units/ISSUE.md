# Timer prints "60.00s" and "1000.00ms"

`ic.timer.format_duration(seconds)` picks a unit first and rounds to two
decimals after. A duration just under a unit's limit is therefore printed as a
full unit: `59.999` gives `60.00s` and `0.9999996` gives `1000.00ms`.

The printed number should never reach its unit's limit. When rounding reaches
it, the next unit is used: `59.999` is `1m 0.00s`, `0.9999996` is `1.00s`. This
holds at every step (ns, us, ms, s, minutes, hours). Other durations print
exactly as before.
