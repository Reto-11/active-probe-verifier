from collate_sqllineage.runner import LineageRunner


def endpoints(sql):
    paths = LineageRunner(sql, dialect="ansi").get_column_lineage()
    return {
        tuple(".".join(str(col).split(".")[-2:]) for col in (path[0], path[-1]))
        for path in paths
    }


def test_s6_column_loaded_from_other_column_of_same_table_is_not_a_start():
    sql = """INSERT INTO tab1
SELECT b AS a FROM tab1;
INSERT INTO tab2
SELECT a FROM tab1;"""
    assert endpoints(sql) == {("tab1.b", "tab2.a")}
