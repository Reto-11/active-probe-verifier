from dagster._core.storage.db_io_manager import TablePartitionDimension, TableSlice
from dagster_gcp.bigquery.io_manager import BigQueryClient


def test_s5_non_ascii_space_unchanged():
    keys = ["Jean\u00a0Dupont", "\U0001F468\u200d\U0001F469\u200d\U0001F467"]
    sql = BigQueryClient.get_select_statement(
        TableSlice(
            database="db",
            schema="schema1",
            table="table1",
            partition_dimensions=[
                TablePartitionDimension(partition_expr="my_col", partitions=keys)
            ],
        )
    )
    expected = (
        "SELECT * FROM `db.schema1.table1` WHERE\nmy_col in ("
        + ", ".join(f"'{k}'" for k in keys)
        + ")"
    )
    assert sql == expected
