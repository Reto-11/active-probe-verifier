# Column lineage into a table disappears when the statement also reads that table

When a statement writes a table and also reads it, as incremental loads usually do, `LineageRunner(sql).get_column_lineage()` loses the lineage coming from the other tables.

```python
from collate_sqllineage.runner import LineageRunner

sql = """INSERT INTO tab1
SELECT s.id, s.num FROM src AS s
UNION ALL
SELECT t.id, t.num FROM tab1 AS t"""
print(LineageRunner(sql).get_column_lineage())
```

This reports nothing. I expect a path from `src.id` to `tab1.id` and one from `src.num` to `tab1.num`, exactly as if the second branch were not there.

## Expected behaviour

Reading a table back must not hide the lineage that other tables contribute to it. This holds for `INSERT INTO ... SELECT` and `CREATE TABLE ... AS SELECT`, for named columns and `*`, and however the table is read back: directly, or through a CTE or (nested) subquery, and whether the values read are selected again or only used in a join condition or a filter.

In general, looking at the first and last column of each reported path, over all the statements given to the runner:

- A path ends at a table's column when that column's values are not passed on to a column of any other table. Being read back into its own table, or being read only for a join or filter, does not count as passing values on. This also applies when the read happens in a later statement that writes a different table.
- A table column whose values do go on to another table is still an intermediate step, not an end, even if its table also reads itself or the column is also used in a filter. With `src` -> `tab2` -> `tab3`, only `src` -> `tab3` is reported.
- A path starts at a table's column that nothing feeds. A column fed only by itself counts as such a start, so if `tab1` is only ever loaded from itself and `tab2` is then loaded from `tab1`, `tab1` -> `tab2` is reported.
- If two statements load two tables purely from each other, both directions are reported.
- A column is never reported as its own source. A statement that only copies a table's columns onto themselves has no column lineage. Loading one column of a table from a different column of the same table is still reported, as it is today.

Results for statements that do not read back a table they write, including multi-statement chains, should stay as they are.
