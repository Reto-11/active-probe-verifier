# BigQuery I/O manager: partition keys with quotes, backslashes or control characters break or select the wrong rows

I use the BigQuery I/O manager with statically partitioned assets, and some of my partition keys are free text such as customer names and Windows paths. Loading or re-materializing those partitions either fails with a BigQuery syntax error or filters on a different value than the partition key.

```python
from dagster._core.storage.db_io_manager import TablePartitionDimension, TableSlice
from dagster_gcp.bigquery.io_manager import BigQueryClient

print(BigQueryClient.get_select_statement(TableSlice(
    database="db", schema="schema1", table="table1",
    partition_dimensions=[
        TablePartitionDimension(partition_expr="my_col", partitions=["O'Brien"])
    ],
)))
# SELECT * FROM `db.schema1.table1` WHERE
# my_col in ('O''Brien')      <- BigQuery rejects this
```

## Expected behaviour

When BigQuery parses the statement under its own (GoogleSQL) string literal rules, each literal must denote exactly the partition key it was made from, character for character. This holds for any key containing single or double quotes, backslashes, or control characters (line breaks, tabs and so on), wherever they occur in the key and in whatever combination. A key containing a backslash followed by `n` is those two characters, not a line break. Note that BigQuery does not allow a raw line feed or carriage return inside a quoted literal.

This applies to every key of every static partition dimension, including multi-partitioned assets that combine static and time-window dimensions. It applies both to the `SELECT` that loads a partition and to the `DELETE` that clears it before a write.

The statement keeps its present shape: `<partition_expr> in ('...', '...')`, with one single-quoted literal per key, in the order given, and dimensions joined by `AND`. Where a character needs special spelling inside a literal, any spelling that BigQuery reads back as the same character is fine.

## What must not change

- Keys with no quotes, backslashes or control characters give exactly the same SQL as today. That includes spaces, other punctuation, accented letters and emoji, which stay written as themselves.
- `partition_expr` is written as configured, even if it is an expression that contains quotes.
- Time-window conditions, selected columns and `SELECT`s on unpartitioned tables are the same as today.
