# Contract: collate-sqllineage

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. s1: When an INSERT ... SELECT or CREATE TABLE ... AS SELECT reads its own target directly (union branch or join, named columns or *), the column lineage from the other tables into the target is reported in full.
- S2. s2: The same holds when the target is read back through a CTE or a (nested) subquery and its values are selected again.
- S3. s3: The same holds when the target is read back only for a join condition or a filter; a table column read only for a filter in a later statement writing another table also remains the end of its path.
- S4. s4: Across statements, a table column whose values go on to another table is an intermediate step and not an end, even if its table reads itself or the column is also used in a filter.
- S5. s5: A column is never reported as its own source; a column fed only by itself counts as the start of paths into other tables, and two tables loaded purely from each other are reported in both directions.
- S6. s6: Statements that do not read back a table they write, and loads of one column from a different column of the same table, give the same column lineage as before.

Left open (no label may depend on these):
- O1. What is reported for recursive CTEs, where the cycle runs through the CTE itself.
- O2. What get_column_lineage(exclude_subquery=False) returns for statements that read their own target.
- O3. Which intermediate columns appear inside a reported path between its first and last column.
- O4. Whether a source is also reported against a second column of the target when it reaches it only through another column of that same target.
- O5. What is reported when two tables load from each other and one of them is also fed by a third table.
