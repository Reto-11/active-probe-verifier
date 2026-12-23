import pytest

from collate_sqllineage.runner import LineageRunner

WRITES = ["INSERT INTO tab1", "CREATE TABLE tab1 AS"]


def endpoints(sql, **kwargs):
    paths = LineageRunner(sql, **kwargs).get_column_lineage()
    return {
        tuple(".".join(str(col).split(".")[-2:]) for col in (path[0], path[-1]))
        for path in paths
    }


def check(sql, *expected):
    """Compare the ends of all paths, with the default dialect and with ansi"""
    assert endpoints(sql) == set(expected)
    assert endpoints(sql, dialect="ansi") == set(expected)


# s1: the target is read back directly


@pytest.mark.parametrize("write", WRITES)
def test_s1_union_branch(write):
    check(
        f"""{write}
SELECT p.id, p.bank_id, COALESCE(u.num, p.num) AS num
FROM src AS p
LEFT JOIN upd AS u ON p.id = u.id
UNION ALL
SELECT p.id, p.bank_id, u.num
FROM tab1 AS p
INNER JOIN upd AS u ON p.id = u.id""",
        ("src.id", "tab1.id"),
        ("src.bank_id", "tab1.bank_id"),
        ("src.num", "tab1.num"),
        ("upd.num", "tab1.num"),
    )


@pytest.mark.parametrize("write", WRITES)
def test_s1_join(write):
    check(
        f"""{write}
SELECT s.id, COALESCE(s.bank_id, t.bank_id) AS bank_id
FROM src AS s
LEFT JOIN tab1 AS t ON s.id = t.id""",
        ("src.id", "tab1.id"),
        ("src.bank_id", "tab1.bank_id"),
    )


def test_s1_wildcard_union():
    check(
        """INSERT INTO tab1
SELECT * FROM src
UNION ALL
SELECT * FROM tab1""",
        ("src.*", "tab1.*"),
    )


# s2: the target is read back through a CTE or subquery


@pytest.mark.parametrize("write", WRITES)
def test_s2_cte(write):
    check(
        f"""{write}
WITH existing AS (SELECT id, bank_id FROM tab1)
SELECT id, bank_id FROM src
UNION ALL
SELECT id, bank_id FROM existing""",
        ("src.id", "tab1.id"),
        ("src.bank_id", "tab1.bank_id"),
    )


@pytest.mark.parametrize("write", WRITES)
def test_s2_subquery(write):
    check(
        f"""{write}
SELECT id, bank_id FROM src
UNION ALL
SELECT x.id, x.bank_id FROM (SELECT id, bank_id FROM tab1) AS x""",
        ("src.id", "tab1.id"),
        ("src.bank_id", "tab1.bank_id"),
    )


def test_s2_nested_subquery():
    check(
        """INSERT INTO tab1
SELECT id FROM src
UNION ALL
SELECT x.id FROM (SELECT y.id FROM (SELECT id FROM tab1) AS y) AS x""",
        ("src.id", "tab1.id"),
    )


# s3: the target is read back only to join on or filter by


@pytest.mark.parametrize("write", WRITES)
def test_s3_cte_join(write):
    check(
        f"""{write}
WITH o AS (SELECT a, b FROM tab1)
SELECT n.a, COALESCE(n.b, o.b) AS b
FROM src AS n
LEFT JOIN o ON o.a = n.a""",
        ("src.a", "tab1.a"),
        ("src.b", "tab1.b"),
    )


@pytest.mark.parametrize("write", WRITES)
def test_s3_subquery_join(write):
    check(
        f"""{write}
SELECT n.a, COALESCE(n.b, o.b) AS b
FROM src AS n
LEFT JOIN (SELECT a, b FROM tab1) AS o ON o.a = n.a""",
        ("src.a", "tab1.a"),
        ("src.b", "tab1.b"),
    )


@pytest.mark.parametrize("write", WRITES)
@pytest.mark.parametrize(
    "condition",
    ["id > (SELECT MAX(id) FROM tab1)", "id NOT IN (SELECT id FROM tab1)"],
)
def test_s3_filter(write, condition):
    check(
        f"""{write}
SELECT id, bank_id FROM src
WHERE {condition}""",
        ("src.id", "tab1.id"),
        ("src.bank_id", "tab1.bank_id"),
    )


def test_s3_filter_in_later_statement():
    check(
        """INSERT INTO tab2 SELECT id FROM src;
INSERT INTO tab3 SELECT id FROM upd WHERE id > (SELECT MAX(id) FROM tab2)""",
        ("src.id", "tab2.id"),
        ("upd.id", "tab3.id"),
    )


# s4: intermediate columns stay intermediate


def test_s4_last_table_reads_itself():
    check(
        """INSERT INTO tab2 SELECT id FROM src;
INSERT INTO tab3 SELECT id FROM tab2 UNION ALL SELECT id FROM tab3""",
        ("src.id", "tab3.id"),
    )


def test_s4_middle_table_reads_itself():
    check(
        """INSERT INTO tab2 SELECT id FROM src UNION ALL SELECT id FROM tab2;
INSERT INTO tab3 SELECT id FROM tab2""",
        ("src.id", "tab3.id"),
    )


def test_s4_last_table_filters_on_itself():
    check(
        """INSERT INTO tab2 SELECT id FROM src;
INSERT INTO tab3 SELECT id FROM tab2 WHERE id > (SELECT MAX(id) FROM tab3)""",
        ("src.id", "tab3.id"),
    )


def test_s4_middle_table_also_used_in_filter():
    check(
        """INSERT INTO tab2 SELECT id FROM src;
INSERT INTO tab3 SELECT id FROM tab2 WHERE id < (SELECT MAX(id) FROM tab2)""",
        ("src.id", "tab3.id"),
    )


# s5: a column is not its own source, but can start other paths


def test_s5_only_target_read():
    check("INSERT INTO tab1 SELECT id, bank_id FROM tab1")


def test_s5_self_loaded_table_is_a_start():
    check(
        """INSERT INTO tab1 SELECT id FROM tab1;
INSERT INTO tab2 SELECT id FROM tab1""",
        ("tab1.id", "tab2.id"),
    )


def test_s5_tables_loaded_from_each_other():
    check(
        """INSERT INTO tab1 SELECT id FROM tab2;
INSERT INTO tab2 SELECT id FROM tab1""",
        ("tab2.id", "tab1.id"),
        ("tab1.id", "tab2.id"),
    )


# s6: unchanged behaviour


@pytest.mark.parametrize("write", WRITES)
def test_s6_plain_load(write):
    check(
        f"{write} SELECT id, num FROM src",
        ("src.id", "tab1.id"),
        ("src.num", "tab1.num"),
    )


def test_s6_chain():
    check(
        """INSERT INTO tab2 SELECT id FROM src;
INSERT INTO tab3 SELECT id FROM tab2""",
        ("src.id", "tab3.id"),
    )


def test_s6_chain_passing_on_some_columns():
    check(
        """INSERT INTO tab2 SELECT a, b FROM src;
INSERT INTO tab3 SELECT a FROM tab2""",
        ("src.a", "tab3.a"),
        ("src.b", "tab2.b"),
    )


def test_s6_other_column_of_same_table():
    check("INSERT INTO tab1 SELECT a AS b FROM tab1", ("tab1.a", "tab1.b"))
