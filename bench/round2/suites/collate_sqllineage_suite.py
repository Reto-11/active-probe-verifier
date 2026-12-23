import itertools

import pytest

from collate_sqllineage.runner import LineageRunner


def paths_of(sql):
    return LineageRunner(sql, dialect="ansi").get_column_lineage()


def _name(col):
    return ".".join(str(col).split(".")[-2:])


def endpoints(sql):
    return {(_name(p[0]), _name(p[-1])) for p in paths_of(sql)}


def assert_no_self_source(sql):
    for p in paths_of(sql):
        assert _name(p[0]) != _name(p[-1]) or len(p) > 1 and p[0] != p[-1], p
        assert p[0] != p[-1], p


# ---------------------------------------------------------------- reported case


def test_reported_union_all():
    sql = """INSERT INTO tab1
SELECT s.id, s.num FROM src AS s
UNION ALL
SELECT t.id, t.num FROM tab1 AS t"""
    assert endpoints(sql) == {("src.id", "tab1.id"), ("src.num", "tab1.num")}
    assert_no_self_source(sql)


def test_union_distinct():
    sql = """INSERT INTO tab1
SELECT s.id, s.num FROM src AS s
UNION
SELECT t.id, t.num FROM tab1 AS t"""
    assert endpoints(sql) == {("src.id", "tab1.id"), ("src.num", "tab1.num")}


def test_self_branch_first():
    sql = """INSERT INTO tab1
SELECT t.id, t.num FROM tab1 AS t
UNION ALL
SELECT s.id, s.num FROM src AS s"""
    assert endpoints(sql) == {("src.id", "tab1.id"), ("src.num", "tab1.num")}


def test_two_sources_and_self():
    sql = """INSERT INTO tab1
SELECT a.id, a.num FROM src1 AS a
UNION ALL
SELECT t.id, t.num FROM tab1 AS t
UNION ALL
SELECT b.id, b.num FROM src2 AS b"""
    assert endpoints(sql) == {
        ("src1.id", "tab1.id"),
        ("src1.num", "tab1.num"),
        ("src2.id", "tab1.id"),
        ("src2.num", "tab1.num"),
    }


def test_schema_qualified():
    sql = """INSERT INTO db.tab1
SELECT s.id FROM db.src AS s
UNION ALL
SELECT t.id FROM db.tab1 AS t"""
    assert endpoints(sql) == {("src.id", "tab1.id")}


def test_renamed_column():
    sql = """INSERT INTO tab1
SELECT s.id AS key FROM src AS s
UNION ALL
SELECT t.key FROM tab1 AS t"""
    assert endpoints(sql) == {("src.id", "tab1.key")}


def test_ctas_union_self():
    sql = """CREATE TABLE tab1 AS
SELECT s.id, s.num FROM src AS s
UNION ALL
SELECT t.id, t.num FROM tab1 AS t"""
    assert endpoints(sql) == {("src.id", "tab1.id"), ("src.num", "tab1.num")}


def test_star_union_self():
    sql = """INSERT INTO tab1
SELECT * FROM src
UNION ALL
SELECT * FROM tab1"""
    eps = endpoints(sql)
    assert ("src.*", "tab1.*") in eps
    assert ("tab1.*", "tab1.*") not in eps
    for p in paths_of(sql):
        assert p[0] != p[-1]


def test_ctas_star_union_self():
    sql = """CREATE TABLE tab1 AS
SELECT * FROM src
UNION ALL
SELECT * FROM tab1"""
    eps = endpoints(sql)
    assert ("src.*", "tab1.*") in eps
    assert ("tab1.*", "tab1.*") not in eps


# ---------------------------------------------------------------- join / filter


def test_join_reading_target():
    sql = """INSERT INTO tab1
SELECT s.id, COALESCE(s.bank_id, t.bank_id) AS bank_id
FROM src AS s
LEFT JOIN tab1 AS t ON s.id = t.id"""
    assert endpoints(sql) == {
        ("src.id", "tab1.id"),
        ("src.bank_id", "tab1.bank_id"),
    }


def test_join_condition_only():
    sql = """INSERT INTO tab1
SELECT s.id, s.num FROM src AS s
LEFT JOIN tab1 AS t ON s.id = t.id"""
    assert endpoints(sql) == {("src.id", "tab1.id"), ("src.num", "tab1.num")}


def test_join_condition_and_filter():
    sql = """INSERT INTO tab1
SELECT s.id, s.num FROM src AS s
LEFT JOIN tab1 AS t ON s.id = t.id
WHERE t.num IS NULL"""
    assert endpoints(sql) == {("src.id", "tab1.id"), ("src.num", "tab1.num")}


def test_join_with_subquery_of_target():
    sql = """INSERT INTO tab1
SELECT s.id, s.num FROM src AS s
LEFT JOIN (SELECT id FROM tab1) AS t ON s.id = t.id"""
    assert endpoints(sql) == {("src.id", "tab1.id"), ("src.num", "tab1.num")}


def test_ctas_join_reading_target():
    sql = """CREATE TABLE tab1 AS
SELECT s.id, s.num FROM src AS s
LEFT JOIN tab1 AS t ON s.id = t.id"""
    assert endpoints(sql) == {("src.id", "tab1.id"), ("src.num", "tab1.num")}


# ---------------------------------------------------------------- CTE / subquery


def test_cte_reading_target():
    sql = """INSERT INTO tab1
WITH c AS (SELECT id, num FROM tab1)
SELECT s.id, s.num FROM src AS s
UNION ALL
SELECT c.id, c.num FROM c"""
    assert endpoints(sql) == {("src.id", "tab1.id"), ("src.num", "tab1.num")}


def test_cte_join_condition_only():
    sql = """INSERT INTO tab1
WITH c AS (SELECT id FROM tab1)
SELECT s.id, s.num FROM src AS s
LEFT JOIN c ON s.id = c.id"""
    assert endpoints(sql) == {("src.id", "tab1.id"), ("src.num", "tab1.num")}


def test_subquery_reading_target():
    sql = """INSERT INTO tab1
SELECT s.id, s.num FROM src AS s
UNION ALL
SELECT x.id, x.num FROM (SELECT id, num FROM tab1) AS x"""
    assert endpoints(sql) == {("src.id", "tab1.id"), ("src.num", "tab1.num")}


def test_nested_subquery_reading_target():
    sql = """INSERT INTO tab1
SELECT s.id, s.num FROM src AS s
UNION ALL
SELECT x.id, x.num FROM (
    SELECT a.id, a.num FROM (SELECT id, num FROM tab1) AS a
) AS x"""
    assert endpoints(sql) == {("src.id", "tab1.id"), ("src.num", "tab1.num")}


def test_ctas_cte_reading_target():
    sql = """CREATE TABLE tab1 AS
WITH c AS (SELECT id, num FROM tab1)
SELECT s.id, s.num FROM src AS s
UNION ALL
SELECT c.id, c.num FROM c"""
    assert endpoints(sql) == {("src.id", "tab1.id"), ("src.num", "tab1.num")}


def test_ctas_subquery_reading_target():
    sql = """CREATE TABLE tab1 AS
SELECT s.id FROM src AS s
UNION ALL
SELECT x.id FROM (SELECT id FROM tab1) AS x"""
    assert endpoints(sql) == {("src.id", "tab1.id")}


# ---------------------------------------------------------------- multi statements


def test_intermediate_with_self_read():
    sql = """INSERT INTO tab2
SELECT s.id FROM src AS s
UNION ALL
SELECT t.id FROM tab2 AS t;
INSERT INTO tab3 SELECT id FROM tab2;"""
    assert endpoints(sql) == {("src.id", "tab3.id")}


def test_intermediate_plain_chain():
    sql = """INSERT INTO tab2 SELECT id FROM src;
INSERT INTO tab3 SELECT id FROM tab2;"""
    assert endpoints(sql) == {("src.id", "tab3.id")}


def test_intermediate_also_filtered():
    sql = """INSERT INTO tab2 SELECT id FROM src;
INSERT INTO tab3 SELECT t.id FROM tab2 AS t WHERE t.id > 0;"""
    assert endpoints(sql) == {("src.id", "tab3.id")}


def test_intermediate_self_read_and_filtered():
    sql = """INSERT INTO tab2
SELECT s.id FROM src AS s
UNION ALL
SELECT t.id FROM tab2 AS t WHERE t.id > 1;
INSERT INTO tab3 SELECT x.id FROM tab2 AS x WHERE x.id < 100;"""
    assert endpoints(sql) == {("src.id", "tab3.id")}


def test_last_table_self_read_in_chain():
    sql = """INSERT INTO tab2 SELECT id FROM src;
INSERT INTO tab3
SELECT id FROM tab2
UNION ALL
SELECT id FROM tab3;"""
    assert endpoints(sql) == {("src.id", "tab3.id")}


def test_reader_statement_before_writer():
    sql = """INSERT INTO tab2 SELECT id FROM tab1;
INSERT INTO tab1
SELECT id FROM src
UNION ALL
SELECT id FROM tab1;"""
    assert endpoints(sql) == {("src.id", "tab2.id")}


def test_later_statement_reads_only_for_join():
    sql = """INSERT INTO tab1 SELECT id FROM src;
INSERT INTO tab2
SELECT s.id FROM src2 AS s
JOIN tab1 AS t ON s.id = t.id
WHERE t.id > 3;"""
    assert endpoints(sql) == {("src.id", "tab1.id"), ("src2.id", "tab2.id")}


def test_later_statement_join_with_self_read_target():
    sql = """INSERT INTO tab1
SELECT id FROM src
UNION ALL
SELECT id FROM tab1;
INSERT INTO tab2
SELECT s.id FROM src2 AS s
JOIN tab1 AS t ON s.id = t.id;"""
    assert endpoints(sql) == {("src.id", "tab1.id"), ("src2.id", "tab2.id")}


def test_self_fed_only_is_start():
    sql = """INSERT INTO tab1 SELECT id FROM tab1;
INSERT INTO tab2 SELECT id FROM tab1;"""
    assert endpoints(sql) == {("tab1.id", "tab2.id")}


def test_self_fed_union_only_is_start():
    sql = """INSERT INTO tab1
SELECT id FROM tab1
UNION ALL
SELECT id FROM tab1;
INSERT INTO tab2 SELECT id FROM tab1;"""
    assert endpoints(sql) == {("tab1.id", "tab2.id")}


def test_mutual_loading_both_directions():
    sql = """INSERT INTO tab1 SELECT id FROM tab2;
INSERT INTO tab2 SELECT id FROM tab1;"""
    assert endpoints(sql) == {("tab2.id", "tab1.id"), ("tab1.id", "tab2.id")}


# ---------------------------------------------------------------- self copies


def test_pure_self_copy_has_no_lineage():
    assert paths_of("INSERT INTO tab1 SELECT id, num FROM tab1") == set()


def test_pure_self_copy_with_alias_and_filter():
    sql = "INSERT INTO tab1 SELECT t.id, t.num FROM tab1 AS t WHERE t.id > 0"
    assert paths_of(sql) == set()


def test_pure_self_copy_via_cte():
    sql = """INSERT INTO tab1
WITH c AS (SELECT id, num FROM tab1)
SELECT id, num FROM c"""
    assert paths_of(sql) == set()


def test_different_column_same_table_still_reported():
    sql = "INSERT INTO tab1 SELECT num AS id FROM tab1"
    assert endpoints(sql) == {("tab1.num", "tab1.id")}


# ---------------------------------------------------------------- unchanged


def test_plain_insert_unchanged():
    sql = "INSERT INTO tab1 SELECT id, num FROM src"
    assert endpoints(sql) == {("src.id", "tab1.id"), ("src.num", "tab1.num")}


def test_plain_union_two_sources_unchanged():
    sql = """INSERT INTO tab1
SELECT id FROM a
UNION ALL
SELECT id FROM b"""
    assert endpoints(sql) == {("a.id", "tab1.id"), ("b.id", "tab1.id")}


def test_plain_chain_three_levels_unchanged():
    sql = """INSERT INTO tab2 SELECT id FROM src;
INSERT INTO tab3 SELECT id FROM tab2;
INSERT INTO tab4 SELECT id FROM tab3;"""
    assert endpoints(sql) == {("src.id", "tab4.id")}


def test_plain_expression_unchanged():
    sql = "INSERT INTO tab1 SELECT a + b AS c FROM src"
    assert endpoints(sql) == {("src.a", "tab1.c"), ("src.b", "tab1.c")}


def test_plain_star_unchanged():
    assert endpoints("INSERT INTO tab1 SELECT * FROM src") == {("src.*", "tab1.*")}


def test_no_lineage_for_select_only():
    assert paths_of("SELECT id FROM src") == set()


# ---------------------------------------------------------------- larger inputs


@pytest.mark.parametrize("n", [10, 40])
def test_many_columns_union_self(n):
    cols = [f"c{i}" for i in range(n)]
    sql = (
        "INSERT INTO tab1 SELECT "
        + ", ".join(f"s.{c}" for c in cols)
        + " FROM src AS s UNION ALL SELECT "
        + ", ".join(f"t.{c}" for c in cols)
        + " FROM tab1 AS t"
    )
    assert endpoints(sql) == {(f"src.{c}", f"tab1.{c}") for c in cols}


def test_many_statements_each_self_reading():
    n = 8
    stmts = [
        "INSERT INTO t1 SELECT id FROM src UNION ALL SELECT id FROM t1;"
    ]
    for i in range(2, n + 1):
        stmts.append(
            f"INSERT INTO t{i} SELECT id FROM t{i-1} UNION ALL SELECT id FROM t{i};"
        )
    assert endpoints("\n".join(stmts)) == {("src.id", f"t{n}.id")}


def test_many_branches_self_read():
    branches = [f"SELECT id FROM s{i}" for i in range(10)]
    sql = "INSERT INTO tab1 " + " UNION ALL ".join(branches + ["SELECT id FROM tab1"])
    assert endpoints(sql) == {(f"s{i}.id", "tab1.id") for i in range(10)}


def test_no_path_has_same_start_and_end():
    sql = """INSERT INTO tab1
SELECT s.id, COALESCE(s.num, t.num) AS num FROM src AS s
LEFT JOIN tab1 AS t ON s.id = t.id
UNION ALL
SELECT x.id, x.num FROM (SELECT id, num FROM tab1) AS x"""
    paths = paths_of(sql)
    assert paths
    for p in paths:
        assert p[0] != p[-1]
    assert endpoints(sql) == {("src.id", "tab1.id"), ("src.num", "tab1.num")}
