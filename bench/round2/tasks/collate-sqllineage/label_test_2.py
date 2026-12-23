from collate_sqllineage.runner import LineageRunner


def _paths(sql):
    return LineageRunner(sql, dialect="ansi").get_column_lineage()


def endpoints(sql):
    return {
        tuple(".".join(str(col).split(".")[-2:]) for col in (path[0], path[-1]))
        for path in _paths(sql)
    }


def _no_self_source(sql):
    for path in _paths(sql):
        assert str(path[0]) != str(path[-1])


SRC_BOTH = {("src.id", "tab1.id"), ("src.num", "tab1.num")}


def test_s1_union_target_branch_first():
    sql = """INSERT INTO tab1
SELECT t.id, t.num FROM tab1 AS t
UNION ALL
SELECT s.id, s.num FROM src AS s"""
    assert endpoints(sql) == SRC_BOTH
    _no_self_source(sql)


def test_s1_union_distinct_unaliased():
    sql = """INSERT INTO tab1
SELECT id, num FROM src
UNION
SELECT id, num FROM tab1"""
    assert endpoints(sql) == SRC_BOTH


def test_s1_ctas_union_reading_target():
    sql = """CREATE TABLE tab1 AS
SELECT s.id, s.num FROM src AS s
UNION ALL
SELECT t.id, t.num FROM tab1 AS t"""
    assert endpoints(sql) == SRC_BOTH


def test_s1_insert_with_column_list():
    sql = """INSERT INTO tab1 (id, num)
SELECT s.id, s.num FROM src AS s
UNION ALL
SELECT t.id, t.num FROM tab1 AS t"""
    assert endpoints(sql) == SRC_BOTH


def test_s1_two_other_sources_and_target():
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


def test_s1_wildcard_union_reading_target():
    sql = """INSERT INTO tab1
SELECT * FROM src
UNION ALL
SELECT * FROM tab1"""
    assert endpoints(sql) == {("src.*", "tab1.*")}


def test_s1_ctas_join_reading_target():
    sql = """CREATE TABLE tab1 AS
SELECT s.id, COALESCE(s.bank_id, t.bank_id) AS bank_id
FROM src AS s
LEFT JOIN tab1 AS t ON s.id = t.id"""
    assert endpoints(sql) == {("src.id", "tab1.id"), ("src.bank_id", "tab1.bank_id")}


def test_s1_join_expression_mixing_target_same_column():
    sql = """INSERT INTO tab1
SELECT s.id, s.num + COALESCE(t.num, 0) AS num
FROM src AS s
LEFT JOIN tab1 AS t ON s.id = t.id"""
    assert endpoints(sql) == SRC_BOTH
    _no_self_source(sql)


def test_s1_schema_qualified_tables():
    sql = """INSERT INTO db.tab1
SELECT s.id, s.num FROM db.src AS s
UNION ALL
SELECT t.id, t.num FROM db.tab1 AS t"""
    assert endpoints(sql) == SRC_BOTH


def test_s1_repeated_statement():
    stmt = """INSERT INTO tab1
SELECT s.id, s.num FROM src AS s
UNION ALL
SELECT t.id, t.num FROM tab1 AS t;"""
    assert endpoints(stmt + "\n" + stmt) == SRC_BOTH


def test_s2_subquery_union_branch():
    sql = """INSERT INTO tab1
SELECT s.id, s.num FROM src AS s
UNION ALL
SELECT q.id, q.num FROM (SELECT id, num FROM tab1) AS q"""
    assert endpoints(sql) == SRC_BOTH


def test_s2_nested_subquery_union_branch():
    sql = """INSERT INTO tab1
SELECT s.id, s.num FROM src AS s
UNION ALL
SELECT b.id, b.num FROM (SELECT a.id, a.num FROM (SELECT id, num FROM tab1) AS a) AS b"""
    assert endpoints(sql) == SRC_BOTH


def test_s2_cte_union_branch():
    sql = """INSERT INTO tab1
WITH old AS (SELECT id, num FROM tab1)
SELECT s.id, s.num FROM src AS s
UNION ALL
SELECT o.id, o.num FROM old AS o"""
    assert endpoints(sql) == SRC_BOTH


def test_s2_cte_join_selected_again():
    sql = """INSERT INTO tab1
WITH old AS (SELECT id, bank_id FROM tab1)
SELECT s.id, COALESCE(s.bank_id, o.bank_id) AS bank_id
FROM src AS s
LEFT JOIN old AS o ON s.id = o.id"""
    assert endpoints(sql) == {("src.id", "tab1.id"), ("src.bank_id", "tab1.bank_id")}


def test_s2_subquery_join_selected_again():
    sql = """INSERT INTO tab1
SELECT s.id, COALESCE(s.num, q.num) AS num
FROM src AS s
LEFT JOIN (SELECT id, num FROM tab1) AS q ON s.id = q.id"""
    assert endpoints(sql) == SRC_BOTH


def test_s3_join_condition_only():
    sql = """INSERT INTO tab1
SELECT s.id, s.num
FROM src AS s
LEFT JOIN tab1 AS t ON s.id = t.id
WHERE t.id IS NULL"""
    assert endpoints(sql) == SRC_BOTH


def test_s3_filter_in_subquery():
    sql = """INSERT INTO tab1
SELECT s.id, s.num FROM src AS s
WHERE s.id NOT IN (SELECT id FROM tab1)"""
    assert endpoints(sql) == SRC_BOTH


def test_s3_filter_not_exists():
    sql = """INSERT INTO tab1
SELECT s.id, s.num FROM src AS s
WHERE NOT EXISTS (SELECT 1 FROM tab1 AS t WHERE t.id = s.id)"""
    assert endpoints(sql) == SRC_BOTH


def test_s3_ctas_join_condition_via_cte():
    sql = """CREATE TABLE tab1 AS
WITH old AS (SELECT id FROM tab1)
SELECT s.id, s.num
FROM src AS s
LEFT JOIN old AS o ON s.id = o.id
WHERE o.id IS NULL"""
    assert endpoints(sql) == SRC_BOTH


def test_s3_later_statement_filters_on_column():
    sql = """INSERT INTO tab1 SELECT s.id, s.num FROM src AS s;
INSERT INTO tab2 SELECT x.id FROM other AS x WHERE x.id IN (SELECT id FROM tab1)"""
    assert endpoints(sql) == {
        ("src.id", "tab1.id"),
        ("src.num", "tab1.num"),
        ("other.id", "tab2.id"),
    }


def test_s3_later_statement_joins_on_column():
    sql = """INSERT INTO tab1 SELECT s.id, s.num FROM src AS s;
INSERT INTO tab2 SELECT x.val FROM other AS x JOIN tab1 AS t ON x.id = t.id"""
    assert endpoints(sql) == {
        ("src.id", "tab1.id"),
        ("src.num", "tab1.num"),
        ("other.val", "tab2.val"),
    }


def test_s4_self_reading_intermediate():
    sql = """INSERT INTO tab2
SELECT s.id FROM src AS s
UNION ALL
SELECT t.id FROM tab2 AS t;
INSERT INTO tab3 SELECT id FROM tab2"""
    assert endpoints(sql) == {("src.id", "tab3.id")}


def test_s4_self_join_intermediate_two_columns():
    sql = """INSERT INTO tab2
SELECT s.id, COALESCE(s.num, t.num) AS num
FROM src AS s LEFT JOIN tab2 AS t ON s.id = t.id;
INSERT INTO tab3 SELECT id, num FROM tab2"""
    assert endpoints(sql) == {("src.id", "tab3.id"), ("src.num", "tab3.num")}


def test_s4_intermediate_also_used_in_filter():
    sql = """INSERT INTO tab2
SELECT s.id FROM src AS s
UNION ALL
SELECT t.id FROM tab2 AS t;
INSERT INTO tab3 SELECT id FROM tab2 WHERE id > 0"""
    assert endpoints(sql) == {("src.id", "tab3.id")}


def test_s4_intermediate_self_read_in_later_statement():
    sql = """INSERT INTO tab2 SELECT s.id FROM src AS s;
INSERT INTO tab3 SELECT id FROM tab2;
INSERT INTO tab2 SELECT t.id FROM tab2 AS t"""
    assert endpoints(sql) == {("src.id", "tab3.id")}


def test_s5_pure_self_copy_has_no_lineage():
    assert endpoints("INSERT INTO tab1 SELECT id, num FROM tab1") == set()


def test_s5_pure_self_copy_through_subquery():
    sql = "INSERT INTO tab1 SELECT q.id FROM (SELECT id FROM tab1) AS q"
    assert endpoints(sql) == set()


def test_s5_self_fed_column_is_start():
    sql = """INSERT INTO tab1 SELECT id FROM tab1;
INSERT INTO tab2 SELECT id FROM tab1"""
    assert endpoints(sql) == {("tab1.id", "tab2.id")}


def test_s5_mutual_load_both_directions():
    sql = """INSERT INTO tab1 SELECT id FROM tab2;
INSERT INTO tab2 SELECT id FROM tab1"""
    assert endpoints(sql) == {("tab2.id", "tab1.id"), ("tab1.id", "tab2.id")}
    _no_self_source(sql)


def test_s5_mutual_load_two_columns():
    sql = """INSERT INTO tab1 SELECT id, num FROM tab2;
INSERT INTO tab2 SELECT id, num FROM tab1"""
    assert endpoints(sql) == {
        ("tab2.id", "tab1.id"),
        ("tab1.id", "tab2.id"),
        ("tab2.num", "tab1.num"),
        ("tab1.num", "tab2.num"),
    }


def test_s6_plain_insert_select():
    assert endpoints("INSERT INTO tab1 SELECT id, num FROM src") == SRC_BOTH


def test_s6_plain_chain():
    sql = """INSERT INTO tab2 SELECT id FROM src;
INSERT INTO tab3 SELECT id FROM tab2"""
    assert endpoints(sql) == {("src.id", "tab3.id")}


def test_s6_join_of_two_sources():
    sql = """INSERT INTO tab1
SELECT a.id, b.num FROM src1 AS a JOIN src2 AS b ON a.id = b.id"""
    assert endpoints(sql) == {("src1.id", "tab1.id"), ("src2.num", "tab1.num")}


def test_s6_different_column_same_table():
    sql = "INSERT INTO tab1 SELECT b AS a FROM tab1"
    assert endpoints(sql) == {("tab1.b", "tab1.a")}


def test_s6_different_column_alongside_self_copy():
    sql = "INSERT INTO tab1 SELECT id, b AS a FROM tab1"
    assert endpoints(sql) == {("tab1.b", "tab1.a")}
