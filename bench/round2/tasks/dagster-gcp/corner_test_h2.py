from dagster._core.storage.db_io_manager import TablePartitionDimension, TableSlice
from dagster_gcp.bigquery.io_manager import BigQueryClient


def test_s3_many_line_breaks_not_raw():
    key = chr(10).join(f"line {i}" for i in range(40))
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
    head = "SELECT * FROM `db.schema1.table1` WHERE\n"
    assert sql.startswith(head)
    body = sql[len(head) :]
    assert body.startswith("my_col in ('")
    assert chr(10) not in body
    assert chr(13) not in body
