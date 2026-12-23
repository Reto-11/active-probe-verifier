# Sunday as both 0 and 7 is described wrongly

In the default numbering, 0 and 7 are both Sunday. Descriptions get this wrong
when an expression uses both:

- `0 0 * * 0,7` gives "At 12:00 AM, only on Sunday and Sunday"
- `0 0 * * 0-7` gives "At 12:00 AM, Sunday through Sunday"

A day in a list should be named once: `0,7` is "At 12:00 AM, only on Sunday" and
`0,1,7` is "At 12:00 AM, only on Sunday and Monday". The range from Sunday to
Sunday is the whole week: "At 12:00 AM, Sunday through Saturday". The same goes
for the name form (`SUN-7`, `SUN,7`, any letter case) and for numbers written
with a leading zero (`00-7`, `0-07`). Everything else stays as it is, including
`1-7` and the numbering with `day_of_week_start_index_zero = False`, where 7 is
Saturday.
