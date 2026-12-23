import keyword
import re

import pytest
from sqlalchemy import (
    INTEGER,
    VARCHAR,
    Column,
    ForeignKeyConstraint,
    MetaData,
    Table,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.orm import Session

from sqlacodegen.generators import DataclassGenerator, DeclarativeGenerator

REMOTE_RE = re.compile(r"remote_side['\"]?\s*[=:]\s*['\"]?\[([^\]]*)\]")


def attr(name):
    return name + "_" if keyword.iskeyword(name) else name


def generate(metadata, cls=DeclarativeGenerator, options=()):
    return cls(metadata, create_engine("sqlite://"), list(options)).generate()


def remote_sides(code):
    result = []
    for m in REMOTE_RE.finditer(code):
        names = [
            n.strip().strip("'\"") for n in m.group(1).split(",") if n.strip()
        ]
        assert len(names) == len(set(names)), f"duplicate columns in {names}"
        result.append(sorted(names))
    return sorted(result)


def build(columns, pk, uniques, fks, schema=None, table_name="simple_items"):
    metadata = MetaData()
    cols = [
        Column(c, INTEGER, primary_key=(c in pk), nullable=(c not in pk))
        for c in columns
    ]
    args = list(cols)
    for u in uniques:
        args.append(UniqueConstraint(*u))
    prefix = f"{schema}.{table_name}" if schema else table_name
    for own, ref in fks:
        args.append(ForeignKeyConstraint(own, [f"{prefix}.{r}" for r in ref]))
    Table(table_name, metadata, *args, schema=schema)
    return metadata


CASES = {
    "composite_unique": (
        ["id", "scheme", "code", "parent_scheme", "parent_code"],
        ["id"],
        [("scheme", "code")],
        [(["parent_scheme", "parent_code"], ["scheme", "code"])],
    ),
    "single_unique": (
        ["id", "ref", "parent_ref"],
        ["id"],
        [("ref",)],
        [(["parent_ref"], ["ref"])],
    ),
    "part_of_composite_pk": (
        ["a", "b", "pa"],
        ["a", "b"],
        [],
        [(["pa"], ["a"])],
    ),
    "shares_pk_column": (
        ["id", "region", "code", "pcode"],
        ["id", "region"],
        [("code", "region")],
        [(["pcode", "region"], ["code", "region"])],
    ),
    "four_columns": (
        ["id", "a", "b", "c", "d", "pa", "pb", "pc", "pd"],
        ["id"],
        [("a", "b", "c", "d")],
        [(["pa", "pb", "pc", "pd"], ["a", "b", "c", "d"])],
    ),
    "reordered": (
        ["id", "a", "b", "pa", "pb"],
        ["id"],
        [("a", "b")],
        [(["pb", "pa"], ["b", "a"])],
    ),
    "pk_plus_unique_col": (
        ["id", "code", "pid", "pcode"],
        ["id"],
        [("id", "code")],
        [(["pid", "pcode"], ["id", "code"])],
    ),
    "keyword_column": (
        ["id", "class", "parent_class"],
        ["id"],
        [("class",)],
        [(["parent_class"], ["class"])],
    ),
    "whole_single_pk": (
        ["id", "parent_id"],
        ["id"],
        [],
        [(["parent_id"], ["id"])],
    ),
    "whole_composite_pk": (
        ["a", "b", "pa", "pb"],
        ["a", "b"],
        [],
        [(["pa", "pb"], ["a", "b"])],
    ),
    "two_fks": (
        ["id", "code", "parent_id", "alt_code"],
        ["id"],
        [("code",)],
        [(["parent_id"], ["id"]), (["alt_code"], ["code"])],
    ),
    "two_composite_fks": (
        ["id", "a", "b", "c", "d", "pa", "pb", "qc", "qd"],
        ["id"],
        [("a", "b"), ("c", "d")],
        [(["pa", "pb"], ["a", "b"]), (["qc", "qd"], ["c", "d"])],
    ),
}


def expected(case, bidi=True):
    _, _, _, fks = CASES[case]
    out = []
    for own, ref in fks:
        out.append(sorted(attr(r) for r in ref))
        if bidi:
            out.append(sorted(attr(o) for o in own))
    return sorted(out)


def metadata_for(case, schema=None):
    cols, pk, uniques, fks = CASES[case]
    return build(cols, pk, uniques, fks, schema=schema)


GENERATORS = [DeclarativeGenerator, DataclassGenerator]


def get_sqlmodel():
    pytest.importorskip("sqlmodel")
    from sqlacodegen.generators import SQLModelGenerator

    return SQLModelGenerator


def load(code):
    ns = {"__name__": "generated_models"}
    exec(code, ns)
    return ns


def rel_summary(ns):
    base = ns["Base"]
    base.registry.configure()
    out = []
    for mapper in base.registry.mappers:
        for rel in mapper.relationships:
            out.append(
                (rel.direction.name, sorted(c.name for c in rel.remote_side))
            )
    return sorted(out)


def expected_db_summary(case):
    _, _, _, fks = CASES[case]
    out = []
    for own, ref in fks:
        out.append(("MANYTOONE", sorted(ref)))
        out.append(("ONETOMANY", sorted(own)))
    return sorted(out)


def test_issue_case_exact():
    code = generate(metadata_for("composite_unique"))
    assert "remote_side=[scheme, code]" in code
    assert "remote_side=[id]" not in code
    assert "remote_side=[parent_scheme, parent_code]" in code


@pytest.mark.parametrize("case", sorted(CASES))
@pytest.mark.parametrize("cls", GENERATORS)
def test_remote_side_text(case, cls):
    code = generate(metadata_for(case), cls)
    assert remote_sides(code) == expected(case)


@pytest.mark.parametrize("case", sorted(CASES))
def test_remote_side_sqlmodel(case):
    cls = get_sqlmodel()
    code = generate(metadata_for(case), cls)
    assert remote_sides(code) == expected(case)


@pytest.mark.parametrize("case", sorted(CASES))
@pytest.mark.parametrize("cls", GENERATORS)
def test_nobidi(case, cls):
    code = generate(metadata_for(case), cls, ["nobidi"])
    assert remote_sides(code) == expected(case, bidi=False)


def test_nobidi_sqlmodel():
    cls = get_sqlmodel()
    code = generate(metadata_for("composite_unique"), cls, ["nobidi"])
    assert remote_sides(code) == [["code", "scheme"]]


@pytest.mark.parametrize(
    "case",
    ["composite_unique", "single_unique", "shares_pk_column", "two_fks",
     "keyword_column", "whole_composite_pk"],
)
@pytest.mark.parametrize("cls", GENERATORS)
def test_named_schema(case, cls):
    code = generate(metadata_for(case, schema="myschema"), cls)
    assert remote_sides(code) == expected(case)


def test_named_schema_sqlmodel():
    cls = get_sqlmodel()
    code = generate(metadata_for("composite_unique", schema="myschema"), cls)
    assert remote_sides(code) == expected("composite_unique")


@pytest.mark.parametrize(
    "case",
    [
        "composite_unique",
        "single_unique",
        "shares_pk_column",
        "four_columns",
        "reordered",
        "pk_plus_unique_col",
        "whole_single_pk",
        "whole_composite_pk",
        "two_fks",
        "two_composite_fks",
    ],
)
def test_declarative_mappers_configure(case):
    code = generate(metadata_for(case))
    ns = load(code)
    try:
        assert rel_summary(ns) == expected_db_summary(case)
    finally:
        ns["Base"].registry.dispose()


def test_declarative_mappers_configure_keyword_column():
    code = generate(metadata_for("keyword_column"))
    ns = load(code)
    try:
        assert rel_summary(ns) == expected_db_summary("keyword_column")
    finally:
        ns["Base"].registry.dispose()


def test_declarative_nobidi_mappers_configure():
    code = generate(metadata_for("composite_unique"), options=["nobidi"])
    ns = load(code)
    try:
        assert rel_summary(ns) == [("MANYTOONE", ["code", "scheme"])]
    finally:
        ns["Base"].registry.dispose()


def _find_rel(cls, direction):
    rels = [r for r in cls.__mapper__.relationships if r.direction.name == direction]
    assert len(rels) == 1
    return rels[0].key


def test_navigation_composite_unique():
    code = generate(metadata_for("composite_unique"))
    ns = load(code)
    try:
        ns["Base"].registry.configure()
        cls = ns["SimpleItems"]
        fwd = _find_rel(cls, "MANYTOONE")
        rev = _find_rel(cls, "ONETOMANY")
        engine = create_engine("sqlite://")
        ns["Base"].metadata.create_all(engine)
        with Session(engine) as s:
            s.add_all(
                [
                    cls(id=1, scheme="x", code="a"),
                    cls(id=2, scheme="x", code="b"),
                    cls(id=3, scheme="y", code="a"),
                    cls(id=10, scheme="z", code="c1",
                        parent_scheme="x", parent_code="a"),
                    cls(id=11, scheme="z", code="c2",
                        parent_scheme="x", parent_code="a"),
                    cls(id=12, scheme="z", code="c3",
                        parent_scheme="y", parent_code="a"),
                ]
            )
            s.commit()
            s.expire_all()
            c1 = s.get(cls, 10)
            assert getattr(c1, fwd).id == 1
            assert s.get(cls, 12).__getattribute__(fwd).id == 3
            assert getattr(s.get(cls, 1), fwd) is None
            assert sorted(c.id for c in getattr(s.get(cls, 1), rev)) == [10, 11]
            assert [c.id for c in getattr(s.get(cls, 3), rev)] == [12]
            assert getattr(s.get(cls, 2), rev) == []
    finally:
        ns["Base"].registry.dispose()


def test_navigation_two_fks():
    code = generate(metadata_for("two_fks"))
    ns = load(code)
    try:
        ns["Base"].registry.configure()
        cls = ns["SimpleItems"]
        engine = create_engine("sqlite://")
        ns["Base"].metadata.create_all(engine)
        with Session(engine) as s:
            s.add_all(
                [
                    cls(id=1, code=101),
                    cls(id=2, code=102),
                    cls(id=3, code=103, parent_id=1, alt_code=102),
                ]
            )
            s.commit()
            s.expire_all()
            item = s.get(cls, 3)
            targets = {}
            for rel in cls.__mapper__.relationships:
                if rel.direction.name == "MANYTOONE":
                    cols = tuple(sorted(c.name for c in rel.remote_side))
                    targets[cols] = getattr(item, rel.key)
            assert targets[("id",)].id == 1
            assert targets[("code",)].id == 2
    finally:
        ns["Base"].registry.dispose()


def test_navigation_whole_pk_unchanged():
    code = generate(metadata_for("whole_single_pk"))
    ns = load(code)
    try:
        ns["Base"].registry.configure()
        cls = ns["SimpleItems"]
        fwd = _find_rel(cls, "MANYTOONE")
        rev = _find_rel(cls, "ONETOMANY")
        engine = create_engine("sqlite://")
        ns["Base"].metadata.create_all(engine)
        with Session(engine) as s:
            s.add_all([cls(id=1), cls(id=2, parent_id=1), cls(id=3, parent_id=1)])
            s.commit()
            s.expire_all()
            assert getattr(s.get(cls, 2), fwd).id == 1
            assert sorted(c.id for c in getattr(s.get(cls, 1), rev)) == [2, 3]
    finally:
        ns["Base"].registry.dispose()


def test_reflected_sqlite():
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE simple_items ("
            "id INTEGER PRIMARY KEY, "
            "scheme VARCHAR NOT NULL, "
            "code VARCHAR NOT NULL, "
            "parent_scheme VARCHAR, "
            "parent_code VARCHAR, "
            "UNIQUE (scheme, code), "
            "FOREIGN KEY (parent_scheme, parent_code) "
            "REFERENCES simple_items (scheme, code))"
        )
    metadata = MetaData()
    metadata.reflect(engine)
    code = DeclarativeGenerator(metadata, engine, []).generate()
    assert "remote_side=[scheme, code]" in code
    assert "remote_side=[id]" not in code
    assert remote_sides(code) == [
        ["code", "scheme"],
        ["parent_code", "parent_scheme"],
    ]
    ns = load(code)
    try:
        assert rel_summary(ns) == [
            ("MANYTOONE", ["code", "scheme"]),
            ("ONETOMANY", ["parent_code", "parent_scheme"]),
        ]
    finally:
        ns["Base"].registry.dispose()


def test_reflected_single_unique_and_pk_target():
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE t ("
            "id INTEGER PRIMARY KEY, "
            "ref VARCHAR UNIQUE, "
            "parent_ref VARCHAR REFERENCES t (ref), "
            "parent_id INTEGER REFERENCES t (id))"
        )
    metadata = MetaData()
    metadata.reflect(engine)
    code = DeclarativeGenerator(metadata, engine, []).generate()
    assert remote_sides(code) == sorted(
        [["ref"], ["parent_ref"], ["id"], ["parent_id"]]
    )
    ns = load(code)
    try:
        ns["Base"].registry.configure()
    finally:
        ns["Base"].registry.dispose()


@pytest.mark.parametrize("cls", GENERATORS)
def test_many_to_many_self_no_remote_side(cls):
    metadata = MetaData()
    Table("nodes", metadata, Column("id", INTEGER, primary_key=True))
    Table(
        "node_links",
        metadata,
        Column("a_id", INTEGER, ForeignKeyConstraint(["a_id"], ["nodes.id"]).columns
               if False else INTEGER),
        Column("b_id", INTEGER),
        ForeignKeyConstraint(["a_id"], ["nodes.id"]),
        ForeignKeyConstraint(["b_id"], ["nodes.id"]),
    )
    code = generate(metadata, cls)
    assert "remote_side" not in code
    assert "secondary" in code


@pytest.mark.parametrize("cls", GENERATORS)
def test_other_table_relationship_no_remote_side(cls):
    metadata = MetaData()
    Table("parents", metadata, Column("id", INTEGER, primary_key=True))
    Table(
        "children",
        metadata,
        Column("id", INTEGER, primary_key=True),
        Column("parent_id", INTEGER),
        ForeignKeyConstraint(["parent_id"], ["parents.id"]),
    )
    code = generate(metadata, cls)
    assert "relationship" in code
    assert "remote_side" not in code


@pytest.mark.parametrize("cls", GENERATORS)
def test_selfref_plus_other_table(cls):
    metadata = MetaData()
    Table("owners", metadata, Column("id", INTEGER, primary_key=True))
    Table(
        "items",
        metadata,
        Column("id", INTEGER, primary_key=True),
        Column("code", VARCHAR, nullable=False),
        Column("parent_code", VARCHAR),
        Column("owner_id", INTEGER),
        UniqueConstraint("code"),
        ForeignKeyConstraint(["parent_code"], ["items.code"]),
        ForeignKeyConstraint(["owner_id"], ["owners.id"]),
    )
    code = generate(metadata, cls)
    assert remote_sides(code) == [["code"], ["parent_code"]]


def test_selfref_plus_other_table_declarative_configures():
    metadata = MetaData()
    Table("owners", metadata, Column("id", INTEGER, primary_key=True))
    Table(
        "items",
        metadata,
        Column("id", INTEGER, primary_key=True),
        Column("code", VARCHAR, nullable=False),
        Column("parent_code", VARCHAR),
        Column("owner_id", INTEGER),
        UniqueConstraint("code"),
        ForeignKeyConstraint(["parent_code"], ["items.code"]),
        ForeignKeyConstraint(["owner_id"], ["owners.id"]),
    )
    ns = load(generate(metadata))
    try:
        summary = rel_summary(ns)
        assert ("MANYTOONE", ["code"]) in summary
        assert ("ONETOMANY", ["parent_code"]) in summary
    finally:
        ns["Base"].registry.dispose()


def test_original_existing_test_variant_no_pk_leak():
    code = generate(metadata_for("composite_unique"))
    assert "remote_side=[id]" not in code
    assert "remote_side=[id," not in code
    assert ", id]" not in code.replace("parent_id]", "")


def test_keyword_column_attribute_name():
    code = generate(metadata_for("keyword_column"))
    assert "remote_side=[class_]" in code
    assert "remote_side=[parent_class]" in code
    assert "remote_side=[class]" not in code
