from collate_sqllineage.runner import LineageRunner


def endpoints(sql):
    paths = LineageRunner(sql, dialect="ansi").get_column_lineage()
    return {
        tuple(".".join(str(col).split(".")[-2:]) for col in (path[0], path[-1]))
        for path in paths
    }


def test_s5_mutual_load_with_extra_column():
    sql = """INSERT INTO tab1
SELECT t.a, t.a AS b FROM tab2 AS t;
INSERT INTO tab2
SELECT t.a FROM tab1 AS t"""
    result = endpoints(sql)
    # the two tables are loaded purely from each other: both directions are reported
    assert ("tab2.a", "tab1.a") in result
    assert ("tab1.a", "tab2.a") in result
