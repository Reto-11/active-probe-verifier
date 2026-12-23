from collate_sqllineage.runner import LineageRunner


def endpoints(sql):
    paths = LineageRunner(sql, dialect="ansi").get_column_lineage()
    return {
        tuple(".".join(str(col).split(".")[-2:]) for col in (path[0], path[-1]))
        for path in paths
    }


def test_union_branch_reading_target():
    sql = """INSERT INTO tab1
SELECT s.id, s.num FROM src AS s
UNION ALL
SELECT t.id, t.num FROM tab1 AS t"""
    assert endpoints(sql) == {("src.id", "tab1.id"), ("src.num", "tab1.num")}


def test_join_reading_target():
    sql = """INSERT INTO tab1
SELECT s.id, COALESCE(s.bank_id, t.bank_id) AS bank_id
FROM src AS s
LEFT JOIN tab1 AS t ON s.id = t.id"""
    assert endpoints(sql) == {
        ("src.id", "tab1.id"),
        ("src.bank_id", "tab1.bank_id"),
    }
