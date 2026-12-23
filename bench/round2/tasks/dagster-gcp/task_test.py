from dagster._core.storage.db_io_manager import TablePartitionDimension, TableSlice
from dagster_gcp.bigquery.io_manager import BigQueryClient


def test_select_partition_key_with_single_quote():
    sql = BigQueryClient.get_select_statement(
        TableSlice(
            database="db",
            schema="schema1",
            table="table1",
            partition_dimensions=[
                TablePartitionDimension(partition_expr="my_col", partitions=["O'Brien"])
            ],
        )
    )
    prefix = "SELECT * FROM `db.schema1.table1` WHERE\nmy_col in "
    assert sql.startswith(prefix)
    # Any of BigQuery's spellings of a single quote is acceptable.
    assert sql[len(prefix) :].lower() in {
        r"('o\'brien')",
        r"('o\x27brien')",
        r"('o\u0027brien')",
        r"('o\u00000027brien')",
        r"('o\047brien')",
    }
