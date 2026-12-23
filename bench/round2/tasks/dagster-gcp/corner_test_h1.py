from dagster._core.storage.db_io_manager import TablePartitionDimension, TableSlice
from dagster_gcp.bigquery.io_manager import BigQueryClient


def test_s5_line_separator_text_unchanged():
    key = "Line\u2028Separator"
    sql = BigQueryClient.get_select_statement(
        TableSlice(
            database="db",
            schema="schema1",
            table="table1",
            partition_dimensions=[
                TablePartitionDimension(partition_expr="my_col", partitions=[key])
            ],
        )
    )
    assert sql == "SELECT * FROM `db.schema1.table1` WHERE\nmy_col in ('" + key + "')"
