# Dates come out as numbers when an XLS column also contains other kinds of cells

I load `.xls` files with `agate.Table.from_xls`. If a column holds only dates, everything is fine. If the same column also has something else in it, such as a note typed as text, the dates turn into meaningless numbers.

For example, a sheet with this column:

| when                |
|---------------------|
| unknown             |
| 2026-01-02          |
| 2026-01-02 03:04:05 |

```python
table = agate.Table.from_xls('mixed.xls')
print(list(table.columns['when']))
```

The second value is `'46024.0'` and the third is a similar number with a long fraction. I expected:

```python
['unknown', '2026-01-02', '2026-01-02 03:04:05']
```

What should happen: every date cell in a column that mixes dates with any other kind of cell (text, numbers, booleans, errors) should be loaded as the date that Excel shows, wherever it sits in the column. This has to hold for workbooks using either of Excel's date systems (1900 or 1904), and however I load the sheet (path or file object, `sheet`, `skip_lines`, `header`, `row_limit`).

A mixed column is still a text column by default. In it, a date with no time of day (midnight) should read `YYYY-MM-DD`, however the cell is formatted, and a date with a time should read `YYYY-MM-DD HH:MM:SS`. If I pass my own `column_types` and ask for a date or datetime column, for instance where the only text is `n/a`, I should get the correct dates, with `n/a` as null.

Everything else should stay as it is today. The other cells in a mixed column keep their current values, so a plain number such as 42.5 is still `'42.5'` even next to dates, and empty cells are still null. Columns that contain only dates (with or without empty cells), and columns without any dates, keep their current types and values.
