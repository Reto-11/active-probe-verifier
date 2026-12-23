import itertools
import re
import sys
import types
from collections import Counter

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
    inspect,
    select,
)
from sqlalchemy.orm import Session

from sqlacodegen.generators import (
    DataclassGenerator,
    DeclarativeGenerator,
    SQLModelGenerator,
)

_REMOTE_SIDE = re.compile(r'remote_side\s*=\s*\[([^\]]*)\]')
_counter = itertools.count()


def remote_sides(code):
    found = Counter()
    for match in _REMOTE_SIDE.finditer(code):
        names = frozenset(
            part.strip().strip('\'"')
            for part in match.group(1).split(',')
            if part.strip()
        )
        found[names] += 1
    return found


def sides(*groups):
    return Counter(frozenset(g) for g in groups)


def generate(generator_cls, metadata, options=(), engine=None):
    bind = engine if engine is not None else create_engine('sqlite://')
    return generator_cls(metadata, bind, list(options)).generate()


def model_sides(generator_cls, metadata, table_name, options=()):
    gen = generator_cls(metadata, create_engine('sqlite://'), list(options))
    captured = []
    original = gen.generate_models

    def wrapper(*args, **kwargs):
        result = original(*args, **kwargs)
        captured.append(list(result))
        return result

    gen.generate_models = wrapper
    gen.generate()
    models = captured[-1] if captured else list(original())
    forward, reverse = {}, {}
    for model in models:
        table = getattr(model, 'table', None)
        if table is None or table.name != table_name:
            continue
        for rel in getattr(model, 'relationships', []):
            if rel.source is not model or rel.target is not model:
                continue
            if getattr(rel, 'association_table', None) is not None:
                continue
            key = frozenset(rel.constraint.column_keys)
            side = frozenset(attr.name for attr in (rel.remote_side or []))
            if rel.type.name == 'MANY_TO_ONE':
                forward[key] = side
            elif rel.type.name == 'ONE_TO_MANY':
                reverse[key] = side
    return forward, reverse


def reflected(*ddl):
    engine = create_engine('sqlite://')
    with engine.begin() as conn:
        for statement in ddl:
            conn.exec_driver_sql(statement)
    metadata = MetaData()
    metadata.reflect(engine)
    return metadata, engine


@pytest.fixture
def load_module():
    loaded = []

    def _load(code):
        name = '_label_suite_generated_%d' % next(_counter)
        mod = types.ModuleType(name)
        sys.modules[name] = mod
        loaded.append(name)
        exec(compile(code, '<' + name + '>', 'exec'), mod.__dict__)
        return mod

    yield _load
    for name in loaded:
        mod = sys.modules.pop(name, None)
        base = getattr(mod, 'Base', None) if mod is not None else None
        registry = getattr(base, 'registry', None)
        if registry is not None:
            try:
                registry.dispose()
            except Exception:
                pass


def _mapped_class(mod, table_name):
    for value in list(vars(mod).values()):
        if isinstance(value, type):
            table = getattr(value, '__table__', None)
            if table is not None and getattr(table, 'name', None) == table_name:
                return value
    raise AssertionError('no mapped class for ' + table_name)


def check_runtime(mod, table_name, fks, rows, bidi=True):
    mod.Base.registry.configure()
    cls = _mapped_class(mod, table_name)
    mapper = inspect(cls)
    key_of = {}
    for prop in mapper.column_attrs:
        for col in prop.columns:
            key_of[col.name] = prop.key
    expected_pairs = {frozenset(fk): frozenset(zip(fk, ref)) for fk, ref in fks}
    forward, reverse = {}, {}
    for rel in mapper.relationships:
        if rel.mapper.class_ is not cls or rel.secondary is not None:
            continue
        pairs = frozenset((l.name, r.name) for l, r in rel.local_remote_pairs)
        side = frozenset(c.name for c in rel.remote_side)
        assert side == frozenset(r for _, r in pairs)
        if rel.direction.name == 'MANYTOONE':
            forward[frozenset(l for l, _ in pairs)] = (rel, pairs)
        else:
            assert rel.direction.name == 'ONETOMANY'
            reverse[frozenset(r for _, r in pairs)] = (
                rel,
                frozenset((r, l) for l, r in pairs),
            )
    assert {k: p for k, (_, p) in forward.items()} == expected_pairs
    if bidi:
        assert {k: p for k, (_, p) in reverse.items()} == expected_pairs
    else:
        assert reverse == {}

    columns = [c.name for c in cls.__table__.columns]
    full_rows = [{c: row.get(c) for c in columns} for row in rows]
    engine = create_engine('sqlite://')
    try:
        mod.Base.metadata.create_all(engine)
        with engine.begin() as conn:
            conn.execute(cls.__table__.insert(), full_rows)
        with Session(engine) as session:
            objs = session.scalars(select(cls)).all()
            by_id = {getattr(o, key_of['id']): o for o in objs}
            assert set(by_id) == {r['id'] for r in rows}
            for fk, ref in fks:
                rel = forward[frozenset(fk)][0]
                rev = reverse.get(frozenset(fk))
                for row in rows:
                    values = tuple(row.get(c) for c in fk)
                    parent = None
                    if not any(v is None for v in values):
                        matches = [
                            r['id'] for r in rows
                            if tuple(r.get(c) for c in ref) == values
                        ]
                        parent = matches[0] if matches else None
                    actual = getattr(by_id[row['id']], rel.key)
                    if parent is None:
                        assert actual is None
                    else:
                        assert actual is by_id[parent]
                    if rev is not None:
                        own = tuple(row.get(c) for c in ref)
                        children = {
                            r['id'] for r in rows
                            if not any(r.get(c) is None for c in fk)
                            and tuple(r.get(c) for c in fk) == own
                        }
                        got = {
                            getattr(o, key_of['id'])
                            for o in getattr(by_id[row['id']], rev[0].key)
                        }
                        assert got == children
    finally:
        engine.dispose()


# ---------------------------------------------------------------- tables

def issue_table(metadata, schema=None, name='simple_items'):
    prefix = schema + '.' + name if schema else name
    return Table(
        name,
        metadata,
        Column('id', INTEGER, primary_key=True),
        Column('scheme', VARCHAR, nullable=False),
        Column('code', VARCHAR, nullable=False),
        Column('parent_scheme', VARCHAR),
        Column('parent_code', VARCHAR),
        UniqueConstraint('scheme', 'code'),
        ForeignKeyConstraint(
            ['parent_scheme', 'parent_code'],
            [prefix + '.scheme', prefix + '.code'],
        ),
        schema=schema,
    )


def issue_metadata(schema=None):
    metadata = MetaData()
    issue_table(metadata, schema=schema)
    return metadata


ISSUE_FKS = [(('parent_scheme', 'parent_code'), ('scheme', 'code'))]
ISSUE_ROWS = [
    dict(id=1, scheme='a', code='1'),
    dict(id=2, scheme='a', code='2', parent_scheme='a', parent_code='1'),
    dict(id=3, scheme='b', code='1', parent_scheme='a', parent_code='2'),
    dict(id=4, scheme='b', code='2', parent_scheme='b', parent_code='1'),
    dict(id=5, scheme='c', code='9', parent_scheme='a', parent_code='1'),
]
ISSUE_SIDES = sides({'scheme', 'code'}, {'parent_scheme', 'parent_code'})

ISSUE_DDL = (
    'CREATE TABLE simple_items ('
    ' id INTEGER PRIMARY KEY,'
    ' scheme VARCHAR NOT NULL,'
    ' code VARCHAR NOT NULL,'
    ' parent_scheme VARCHAR,'
    ' parent_code VARCHAR,'
    ' UNIQUE (scheme, code),'
    ' FOREIGN KEY (parent_scheme, parent_code)'
    ' REFERENCES simple_items (scheme, code))'
)


def single_unique_metadata():
    metadata = MetaData()
    Table(
        'simple_items',
        metadata,
        Column('id', INTEGER, primary_key=True),
        Column('code', VARCHAR, nullable=False),
        Column('parent_code', VARCHAR),
        UniqueConstraint('code'),
        ForeignKeyConstraint(['parent_code'], ['simple_items.code']),
    )
    return metadata


def pk_plus_other_metadata():
    metadata = MetaData()
    Table(
        'nodes',
        metadata,
        Column('id', INTEGER, primary_key=True),
        Column('code', VARCHAR, nullable=False),
        Column('parent_id', INTEGER),
        Column('parent_code', VARCHAR),
        UniqueConstraint('id', 'code'),
        ForeignKeyConstraint(
            ['parent_id', 'parent_code'], ['nodes.id', 'nodes.code']
        ),
    )
    return metadata


def part_pk_plus_other_metadata():
    metadata = MetaData()
    Table(
        'versions',
        metadata,
        Column('id', INTEGER, primary_key=True),
        Column('version', INTEGER, primary_key=True),
        Column('code', VARCHAR, nullable=False),
        Column('parent_id', INTEGER),
        Column('parent_code', VARCHAR),
        UniqueConstraint('id', 'code'),
        ForeignKeyConstraint(
            ['parent_id', 'parent_code'], ['versions.id', 'versions.code']
        ),
    )
    return metadata


def only_part_pk_metadata():
    metadata = MetaData()
    Table(
        'versions',
        metadata,
        Column('id', INTEGER, primary_key=True),
        Column('version', INTEGER, primary_key=True),
        Column('parent_id', INTEGER),
        UniqueConstraint('id'),
        ForeignKeyConstraint(['parent_id'], ['versions.id']),
    )
    return metadata


def multi_fk_metadata():
    metadata = MetaData()
    Table(
        'multi_items',
        metadata,
        Column('id', INTEGER, primary_key=True),
        Column('scheme', VARCHAR, nullable=False),
        Column('code', VARCHAR, nullable=False),
        Column('parent_id', INTEGER),
        Column('alt_code', VARCHAR),
        Column('parent_scheme', VARCHAR),
        Column('parent_code', VARCHAR),
        UniqueConstraint('code'),
        UniqueConstraint('scheme', 'code'),
        ForeignKeyConstraint(['parent_id'], ['multi_items.id']),
        ForeignKeyConstraint(['alt_code'], ['multi_items.code']),
        ForeignKeyConstraint(
            ['parent_scheme', 'parent_code'],
            ['multi_items.scheme', 'multi_items.code'],
        ),
    )
    return metadata


MULTI_FKS = [
    (('parent_id',), ('id',)),
    (('alt_code',), ('code',)),
    (('parent_scheme', 'parent_code'), ('scheme', 'code')),
]
MULTI_SIDES = sides(
    {'id'}, {'parent_id'},
    {'code'}, {'alt_code'},
    {'scheme', 'code'}, {'parent_scheme', 'parent_code'},
)


def same_target_metadata():
    metadata = MetaData()
    Table(
        'items',
        metadata,
        Column('id', INTEGER, primary_key=True),
        Column('code', VARCHAR, nullable=False),
        Column('parent_code', VARCHAR),
        Column('origin_code', VARCHAR),
        UniqueConstraint('code'),
        ForeignKeyConstraint(['parent_code'], ['items.code']),
        ForeignKeyConstraint(['origin_code'], ['items.code']),
    )
    return metadata


def keyword_metadata():
    metadata = MetaData()
    Table(
        'items',
        metadata,
        Column('id', INTEGER, primary_key=True),
        Column('class', VARCHAR, nullable=False),
        Column('code', VARCHAR, nullable=False),
        Column('parent_class', VARCHAR),
        Column('parent_code', VARCHAR),
        UniqueConstraint('class', 'code'),
        ForeignKeyConstraint(
            ['parent_class', 'parent_code'], ['items.class', 'items.code']
        ),
    )
    return metadata


KEYWORD_ROWS = [
    {'id': 1, 'class': 'k', 'code': 'a'},
    {'id': 2, 'class': 'k', 'code': 'b', 'parent_class': 'k', 'parent_code': 'a'},
    {'id': 3, 'class': 'j', 'code': 'a', 'parent_class': 'k', 'parent_code': 'b'},
]


# ---------------------------------------------------------------- S1

def test_s1_composite_unique_target_declarative():
    code = generate(DeclarativeGenerator, issue_metadata())
    assert remote_sides(code) == ISSUE_SIDES


def test_s1_single_column_unique_target():
    code = generate(DeclarativeGenerator, single_unique_metadata())
    assert remote_sides(code) == sides({'code'}, {'parent_code'})


def test_s1_three_column_unique_target():
    metadata = MetaData()
    Table(
        'triples',
        metadata,
        Column('id', INTEGER, primary_key=True),
        Column('a', VARCHAR, nullable=False),
        Column('b', VARCHAR, nullable=False),
        Column('c', VARCHAR, nullable=False),
        Column('parent_a', VARCHAR),
        Column('parent_b', VARCHAR),
        Column('parent_c', VARCHAR),
        UniqueConstraint('a', 'b', 'c'),
        ForeignKeyConstraint(
            ['parent_a', 'parent_b', 'parent_c'],
            ['triples.a', 'triples.b', 'triples.c'],
        ),
    )
    code = generate(DeclarativeGenerator, metadata)
    assert remote_sides(code) == sides(
        {'a', 'b', 'c'}, {'parent_a', 'parent_b', 'parent_c'}
    )


# ---------------------------------------------------------------- S2

def test_s2_primary_key_plus_other_column():
    code = generate(DeclarativeGenerator, pk_plus_other_metadata())
    assert remote_sides(code) == sides({'id', 'code'}, {'parent_id', 'parent_code'})


def test_s2_part_of_composite_pk_plus_other_column():
    code = generate(DeclarativeGenerator, part_pk_plus_other_metadata())
    assert remote_sides(code) == sides({'id', 'code'}, {'parent_id', 'parent_code'})


def test_s2_only_part_of_composite_pk():
    code = generate(DeclarativeGenerator, only_part_pk_metadata())
    assert remote_sides(code) == sides({'id'}, {'parent_id'})


# ---------------------------------------------------------------- S3

def test_s3_three_self_fks_each_follow_own_fk():
    code = generate(DeclarativeGenerator, multi_fk_metadata())
    assert remote_sides(code) == MULTI_SIDES


def test_s3_two_fks_to_same_referenced_columns():
    code = generate(DeclarativeGenerator, same_target_metadata())
    assert remote_sides(code) == Counter(
        {
            frozenset({'code'}): 2,
            frozenset({'parent_code'}): 1,
            frozenset({'origin_code'}): 1,
        }
    )


def test_s3_two_tables_each_with_selfref():
    metadata = MetaData()
    Table(
        'cats',
        metadata,
        Column('id', INTEGER, primary_key=True),
        Column('cat_code', VARCHAR, nullable=False),
        Column('parent_cat_code', VARCHAR),
        UniqueConstraint('cat_code'),
        ForeignKeyConstraint(['parent_cat_code'], ['cats.cat_code']),
    )
    Table(
        'dogs',
        metadata,
        Column('id', INTEGER, primary_key=True),
        Column('dscheme', VARCHAR, nullable=False),
        Column('dcode', VARCHAR, nullable=False),
        Column('parent_dscheme', VARCHAR),
        Column('parent_dcode', VARCHAR),
        UniqueConstraint('dscheme', 'dcode'),
        ForeignKeyConstraint(
            ['parent_dscheme', 'parent_dcode'], ['dogs.dscheme', 'dogs.dcode']
        ),
    )
    code = generate(DeclarativeGenerator, metadata)
    assert remote_sides(code) == sides(
        {'cat_code'}, {'parent_cat_code'},
        {'dscheme', 'dcode'}, {'parent_dscheme', 'parent_dcode'},
    )


# ---------------------------------------------------------------- S4

def test_s4_declarative_nobidi():
    code = generate(DeclarativeGenerator, issue_metadata(), ['nobidi'])
    assert remote_sides(code) == sides({'scheme', 'code'})


def test_s4_dataclasses_generator():
    code = generate(DataclassGenerator, issue_metadata())
    assert remote_sides(code) == ISSUE_SIDES


def test_s4_dataclasses_nobidi_pk_overlap():
    code = generate(DataclassGenerator, part_pk_plus_other_metadata(), ['nobidi'])
    assert remote_sides(code) == sides({'id', 'code'})


def test_s4_dataclasses_multiple_fks():
    code = generate(DataclassGenerator, multi_fk_metadata())
    assert remote_sides(code) == MULTI_SIDES


def test_s4_sqlmodel_composite_unique_target():
    forward, reverse = model_sides(SQLModelGenerator, issue_metadata(), 'simple_items')
    key = frozenset({'parent_scheme', 'parent_code'})
    assert forward == {key: frozenset({'scheme', 'code'})}
    assert reverse == {key: key}


def test_s4_sqlmodel_multiple_fks():
    forward, reverse = model_sides(SQLModelGenerator, multi_fk_metadata(), 'multi_items')
    assert forward == {frozenset(fk): frozenset(ref) for fk, ref in MULTI_FKS}
    assert reverse == {frozenset(fk): frozenset(fk) for fk, _ in MULTI_FKS}


def test_s4_sqlmodel_nobidi_only_part_of_pk():
    forward, reverse = model_sides(
        SQLModelGenerator, only_part_pk_metadata(), 'versions', ['nobidi']
    )
    assert forward == {frozenset({'parent_id'}): frozenset({'id'})}
    assert reverse == {}


def test_s4_named_schema():
    code = generate(DeclarativeGenerator, issue_metadata(schema='other'))
    assert remote_sides(code) == ISSUE_SIDES


def test_s4_named_schema_nobidi_dataclasses():
    code = generate(DataclassGenerator, issue_metadata(schema='other'), ['nobidi'])
    assert remote_sides(code) == sides({'scheme', 'code'})


def test_s4_reflected_metadata():
    metadata, engine = reflected(ISSUE_DDL)
    code = generate(DeclarativeGenerator, metadata, engine=engine)
    assert remote_sides(code) == ISSUE_SIDES


def test_s4_keyword_column_uses_attribute_name():
    code = generate(DeclarativeGenerator, keyword_metadata())
    assert remote_sides(code) == sides({'class_', 'code'}, {'parent_class', 'parent_code'})


def test_s4_reflected_keyword_column():
    metadata, engine = reflected(
        'CREATE TABLE items (id INTEGER PRIMARY KEY, "class" VARCHAR NOT NULL,'
        ' parent_class VARCHAR, UNIQUE ("class"),'
        ' FOREIGN KEY (parent_class) REFERENCES items ("class"))'
    )
    code = generate(DeclarativeGenerator, metadata, engine=engine)
    assert remote_sides(code) == sides({'class_'}, {'parent_class'})


# ---------------------------------------------------------------- S5

def test_s5_runtime_issue_example(load_module):
    mod = load_module(generate(DeclarativeGenerator, issue_metadata()))
    check_runtime(mod, 'simple_items', ISSUE_FKS, ISSUE_ROWS)


def test_s5_runtime_single_unique(load_module):
    mod = load_module(generate(DeclarativeGenerator, single_unique_metadata()))
    rows = [
        dict(id=1, code='x'),
        dict(id=2, code='y', parent_code='x'),
        dict(id=3, code='z', parent_code='x'),
        dict(id=4, code='w', parent_code='z'),
    ]
    check_runtime(mod, 'simple_items', [(('parent_code',), ('code',))], rows)


def test_s5_runtime_pk_plus_other(load_module):
    mod = load_module(generate(DeclarativeGenerator, pk_plus_other_metadata()))
    rows = [
        dict(id=1, code='x'),
        dict(id=2, code='y', parent_id=1, parent_code='x'),
        dict(id=3, code='z', parent_id=1, parent_code='y'),
        dict(id=4, code='w', parent_id=2, parent_code='y'),
    ]
    fks = [(('parent_id', 'parent_code'), ('id', 'code'))]
    check_runtime(mod, 'nodes', fks, rows)


def test_s5_runtime_only_part_of_composite_pk(load_module):
    mod = load_module(generate(DeclarativeGenerator, only_part_pk_metadata()))
    rows = [
        dict(id=1, version=1),
        dict(id=2, version=1, parent_id=1),
        dict(id=3, version=1, parent_id=1),
        dict(id=4, version=2, parent_id=2),
    ]
    check_runtime(mod, 'versions', [(('parent_id',), ('id',))], rows)


def test_s5_runtime_multiple_fks(load_module):
    mod = load_module(generate(DeclarativeGenerator, multi_fk_metadata()))
    rows = [
        dict(id=1, scheme='a', code='c1'),
        dict(id=2, scheme='a', code='c2', parent_id=1, alt_code='c3',
             parent_scheme='a', parent_code='c1'),
        dict(id=3, scheme='b', code='c3', parent_id=2, alt_code='c1',
             parent_scheme='a', parent_code='c2'),
    ]
    check_runtime(mod, 'multi_items', MULTI_FKS, rows)


def test_s5_runtime_two_fks_same_target(load_module):
    mod = load_module(generate(DeclarativeGenerator, same_target_metadata()))
    rows = [
        dict(id=1, code='a'),
        dict(id=2, code='b', parent_code='a', origin_code='a'),
        dict(id=3, code='c', parent_code='b', origin_code='a'),
        dict(id=4, code='d', origin_code='c'),
    ]
    fks = [(('parent_code',), ('code',)), (('origin_code',), ('code',))]
    check_runtime(mod, 'items', fks, rows)


def test_s5_runtime_reflected(load_module):
    metadata, engine = reflected(ISSUE_DDL)
    mod = load_module(generate(DeclarativeGenerator, metadata, engine=engine))
    check_runtime(mod, 'simple_items', ISSUE_FKS, ISSUE_ROWS)


def test_s5_runtime_nobidi(load_module):
    mod = load_module(generate(DeclarativeGenerator, issue_metadata(), ['nobidi']))
    check_runtime(mod, 'simple_items', ISSUE_FKS, ISSUE_ROWS, bidi=False)


def test_s5_runtime_keyword_column(load_module):
    mod = load_module(generate(DeclarativeGenerator, keyword_metadata()))
    fks = [(('parent_class', 'parent_code'), ('class', 'code'))]
    check_runtime(mod, 'items', fks, KEYWORD_ROWS)


def test_s5_runtime_with_relationship_to_other_table(load_module):
    metadata = MetaData()
    Table('others', metadata, Column('id', INTEGER, primary_key=True))
    table = issue_table(metadata)
    table.append_column(Column('other_id', INTEGER))
    table.append_constraint(ForeignKeyConstraint(['other_id'], ['others.id']))
    code = generate(DeclarativeGenerator, metadata)
    assert remote_sides(code) == ISSUE_SIDES
    mod = load_module(code)
    check_runtime(mod, 'simple_items', ISSUE_FKS, ISSUE_ROWS)


# ---------------------------------------------------------------- S6

def _single_pk_metadata():
    metadata = MetaData()
    Table(
        'nodes',
        metadata,
        Column('id', INTEGER, primary_key=True),
        Column('parent_id', INTEGER),
        ForeignKeyConstraint(['parent_id'], ['nodes.id']),
    )
    return metadata


def test_s6_single_column_pk_target_unchanged():
    code = generate(DeclarativeGenerator, _single_pk_metadata())
    assert remote_sides(code) == sides({'id'}, {'parent_id'})


def test_s6_composite_pk_target_unchanged():
    metadata = MetaData()
    Table(
        'nodes',
        metadata,
        Column('a', INTEGER, primary_key=True),
        Column('b', INTEGER, primary_key=True),
        Column('parent_a', INTEGER),
        Column('parent_b', INTEGER),
        ForeignKeyConstraint(['parent_a', 'parent_b'], ['nodes.a', 'nodes.b']),
    )
    code = generate(DeclarativeGenerator, metadata)
    assert remote_sides(code) == sides({'a', 'b'}, {'parent_a', 'parent_b'})


def test_s6_runtime_single_pk_target(load_module):
    mod = load_module(generate(DeclarativeGenerator, _single_pk_metadata()))
    rows = [
        dict(id=1),
        dict(id=2, parent_id=1),
        dict(id=3, parent_id=1),
        dict(id=4, parent_id=2),
    ]
    check_runtime(mod, 'nodes', [(('parent_id',), ('id',))], rows)


def test_s6_other_table_has_no_remote_side():
    metadata = MetaData()
    Table('parents', metadata, Column('id', INTEGER, primary_key=True))
    Table(
        'children',
        metadata,
        Column('id', INTEGER, primary_key=True),
        Column('parent_id', INTEGER),
        ForeignKeyConstraint(['parent_id'], ['parents.id']),
    )
    code = generate(DeclarativeGenerator, metadata)
    assert 'remote_side' not in code


def test_s6_many_to_many_has_no_remote_side():
    metadata = MetaData()
    Table('left_items', metadata, Column('id', INTEGER, primary_key=True))
    Table('right_items', metadata, Column('id', INTEGER, primary_key=True))
    Table(
        'left_right',
        metadata,
        Column('left_id', INTEGER),
        Column('right_id', INTEGER),
        ForeignKeyConstraint(['left_id'], ['left_items.id']),
        ForeignKeyConstraint(['right_id'], ['right_items.id']),
    )
    code = generate(DeclarativeGenerator, metadata)
    assert 'remote_side' not in code


def test_s6_self_referential_many_to_many_has_no_remote_side():
    metadata = MetaData()
    Table('tags', metadata, Column('id', INTEGER, primary_key=True))
    Table(
        'tag_links',
        metadata,
        Column('parent_id', INTEGER),
        Column('child_id', INTEGER),
        ForeignKeyConstraint(['parent_id'], ['tags.id']),
        ForeignKeyConstraint(['child_id'], ['tags.id']),
    )
    code = generate(DeclarativeGenerator, metadata)
    assert 'remote_side' not in code


def test_s6_combined_selfref_other_table_and_many_to_many():
    metadata = MetaData()
    Table('others', metadata, Column('id', INTEGER, primary_key=True))
    table = issue_table(metadata)
    table.append_column(Column('other_id', INTEGER))
    table.append_constraint(ForeignKeyConstraint(['other_id'], ['others.id']))
    Table(
        'item_others',
        metadata,
        Column('item_id', INTEGER),
        Column('other_ref', INTEGER),
        ForeignKeyConstraint(['item_id'], ['simple_items.id']),
        ForeignKeyConstraint(['other_ref'], ['others.id']),
    )
    Table('tags', metadata, Column('id', INTEGER, primary_key=True))
    Table(
        'tag_links',
        metadata,
        Column('parent_id', INTEGER),
        Column('child_id', INTEGER),
        ForeignKeyConstraint(['parent_id'], ['tags.id']),
        ForeignKeyConstraint(['child_id'], ['tags.id']),
    )
    code = generate(DeclarativeGenerator, metadata)
    assert remote_sides(code) == ISSUE_SIDES
