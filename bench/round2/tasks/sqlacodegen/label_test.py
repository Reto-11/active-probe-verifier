import ast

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
    text,
)
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.orm import Session, clear_mappers, configure_mappers

from sqlacodegen.generators import (
    DataclassGenerator,
    DeclarativeGenerator,
    SQLModelGenerator,
)

GENERATORS = [DeclarativeGenerator, DataclassGenerator, SQLModelGenerator]


@pytest.fixture(autouse=True)
def _clean_mappers():
    yield
    clear_mappers()


@pytest.fixture
def engine():
    engine = create_engine('sqlite://')
    yield engine
    engine.dispose()


def add_table(metadata, name, columns, pk, uniques=(), fks=(), schema=None):
    # fks: sequence of (local columns, referred table, referred columns)
    prefix = schema + '.' if schema else ''
    Table(
        name,
        metadata,
        *[
            Column(
                col,
                INTEGER if col.endswith('id') else VARCHAR,
                primary_key=col in pk,
            )
            for col in columns
        ],
        *[UniqueConstraint(*cols) for cols in uniques],
        *[
            ForeignKeyConstraint(
                list(cols), [prefix + table + '.' + target for target in targets]
            )
            for cols, table, targets in fks
        ],
        schema=schema,
    )


def items_metadata(case, schema=None):
    columns, pk, uniques, fks = case
    metadata = MetaData()
    add_table(
        metadata,
        'items',
        columns.split(),
        pk.split(),
        [u.split() for u in uniques],
        [(c.split(), 'items', t.split()) for c, t in fks],
        schema,
    )
    return metadata


def column_names(node):
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return [name for elt in node.elts for name in column_names(elt)]
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return column_names(ast.parse(node.value, mode='eval').body)
    if isinstance(node, ast.Attribute):
        return [node.attr]
    if isinstance(node, ast.Name):
        return [node.id]
    raise AssertionError('unexpected remote_side: ' + ast.dump(node))


def remote_sides(code, class_name='Items'):
    # Sorted column names of remote_side (or None) per relationship of the class
    result = []
    for cls in ast.parse(code).body:
        if not isinstance(cls, ast.ClassDef) or cls.name != class_name:
            continue
        for stmt in cls.body:
            call = getattr(stmt, 'value', None)
            if not isinstance(call, ast.Call):
                continue
            func = call.func
            func_name = getattr(func, 'id', getattr(func, 'attr', ''))
            if func_name not in ('relationship', 'Relationship'):
                continue
            kwargs = {kw.arg: kw.value for kw in call.keywords}
            extra = kwargs.get('sa_relationship_kwargs')
            if isinstance(extra, ast.Dict):
                for key, value in zip(extra.keys, extra.values):
                    kwargs[key.value] = value
            node = kwargs.get('remote_side')
            result.append(None if node is None else sorted(column_names(node)))
    return result


def expected_sides(case, bidi=True):
    result = []
    for cols, targets in case[3]:
        result.append(sorted(targets.split()))
        if bidi:
            result.append(sorted(cols.split()))
    return sorted(result)


def load_class(code, name='Items'):
    namespace = {}
    exec(code, namespace)
    configure_mappers()
    return namespace[name]


def mapped_pairs(cls):
    return {
        (
            rel.direction.name,
            frozenset((loc.name, rem.name) for loc, rem in rel.local_remote_pairs),
        )
        for rel in sa_inspect(cls).relationships
    }


def expected_pairs(case):
    result = set()
    for cols, targets in case[3]:
        pairs = list(zip(cols.split(), targets.split()))
        result.add(('MANYTOONE', frozenset(pairs)))
        result.add(('ONETOMANY', frozenset((t, c) for c, t in pairs)))
    return result


# (columns, primary key, unique constraints, [(local columns, referred columns)])
NON_PK = {
    'single': (
        'id code parent_code',
        'id',
        ['code'],
        [('parent_code', 'code')],
    ),
    'composite': (
        'id scheme code parent_scheme parent_code',
        'id',
        ['scheme code'],
        [('parent_scheme parent_code', 'scheme code')],
    ),
    'three_columns': (
        'id a b c parent_a parent_b parent_c',
        'id',
        ['a b c'],
        [('parent_a parent_b parent_c', 'a b c')],
    ),
    'other_order': (
        'id scheme code parent_scheme parent_code',
        'id',
        ['scheme code'],
        [('parent_code parent_scheme', 'code scheme')],
    ),
    'composite_pk_table': (
        'tenant_id id scheme code parent_scheme parent_code',
        'tenant_id id',
        ['scheme code'],
        [('parent_scheme parent_code', 'scheme code')],
    ),
    'other_unique_present': (
        'id label scheme code parent_scheme parent_code',
        'id',
        ['label', 'scheme code'],
        [('parent_scheme parent_code', 'scheme code')],
    ),
}

OVERLAP = {
    'pk_plus_other': (
        'id kind parent_id parent_kind',
        'id',
        ['id kind'],
        [('parent_id parent_kind', 'id kind')],
    ),
    'part_of_pk_plus_other': (
        'tenant_id id code parent_tenant_id parent_code',
        'tenant_id id',
        ['tenant_id code'],
        [('parent_tenant_id parent_code', 'tenant_id code')],
    ),
    'only_part_of_pk': (
        'tenant_id id parent_id',
        'tenant_id id',
        ['id'],
        [('parent_id', 'id')],
    ),
}

SHARED_COLUMN = (
    'tenant_id id code parent_code',
    'tenant_id id',
    ['tenant_id code'],
    [('tenant_id parent_code', 'tenant_id code')],
)

SEVERAL = {
    'pk_and_unique': (
        'id scheme code parent_id alt_scheme alt_code',
        'id',
        ['scheme code'],
        [('parent_id', 'id'), ('alt_scheme alt_code', 'scheme code')],
    ),
    'two_uniques': (
        'id badge scheme code boss_badge alt_scheme alt_code',
        'id',
        ['badge', 'scheme code'],
        [('boss_badge', 'badge'), ('alt_scheme alt_code', 'scheme code')],
    ),
}

TO_PK = {
    'single_pk': (
        'id name parent_id',
        'id',
        [],
        [('parent_id', 'id')],
    ),
    'composite_pk': (
        'tenant_id id parent_tenant_id parent_id',
        'tenant_id id',
        [],
        [('parent_tenant_id parent_id', 'tenant_id id')],
    ),
    'pk_with_unrelated_unique': (
        'id scheme code parent_id',
        'id',
        ['scheme code'],
        [('parent_id', 'id')],
    ),
}


def check_text(case, engine, generator=DeclarativeGenerator, options=(), schema=None):
    metadata = items_metadata(case, schema)
    code = generator(metadata, engine, list(options)).generate()
    sides = remote_sides(code)
    assert None not in sides
    assert sorted(sides) == expected_sides(case, 'nobidi' not in options)
    return code


@pytest.mark.parametrize('name', list(NON_PK))
def test_s1_non_pk_target(name, engine):
    check_text(NON_PK[name], engine)


@pytest.mark.parametrize('name', list(OVERLAP))
def test_s2_target_overlaps_pk(name, engine):
    check_text(OVERLAP[name], engine)


def test_s2_column_shared_by_both_sides(engine):
    check_text(SHARED_COLUMN, engine)


@pytest.mark.parametrize('name', list(SEVERAL))
def test_s3_several_self_references(name, engine):
    case = SEVERAL[name]
    code = check_text(case, engine)
    assert mapped_pairs(load_class(code)) == expected_pairs(case)


@pytest.mark.parametrize('options', [(), ('nobidi',)], ids=['bidi', 'nobidi'])
@pytest.mark.parametrize('generator', GENERATORS)
def test_s4_generators_and_nobidi(generator, options, engine):
    check_text(NON_PK['composite'], engine, generator, options)


@pytest.mark.parametrize('generator', GENERATORS)
def test_s4_generators_overlapping_pk(generator, engine):
    check_text(OVERLAP['pk_plus_other'], engine, generator)


def test_s4_named_schema(engine):
    case = NON_PK['composite']
    code = check_text(case, engine, schema='other')
    assert mapped_pairs(load_class(code)) == expected_pairs(case)


def test_s4_reflected_metadata(engine):
    ddl = (
        'CREATE TABLE items (id INTEGER PRIMARY KEY, scheme VARCHAR NOT NULL, '
        'code VARCHAR NOT NULL, parent_scheme VARCHAR, parent_code VARCHAR, '
        'UNIQUE (scheme, code), FOREIGN KEY (parent_scheme, parent_code) '
        'REFERENCES items (scheme, code))'
    )
    with engine.begin() as conn:
        conn.execute(text(ddl))
    metadata = MetaData()
    metadata.reflect(engine)
    code = DeclarativeGenerator(metadata, engine, []).generate()
    case = NON_PK['composite']
    assert sorted(remote_sides(code)) == expected_sides(case)
    assert mapped_pairs(load_class(code)) == expected_pairs(case)


def test_s4_renamed_attributes(engine):
    case = (
        'id class code parent_class parent_code',
        'id',
        ['class code'],
        [('parent_class parent_code', 'class code')],
    )
    code = DeclarativeGenerator(items_metadata(case), engine, []).generate()
    assert sorted(remote_sides(code)) == sorted(
        [['class_', 'code'], ['parent_class', 'parent_code']]
    )
    assert mapped_pairs(load_class(code)) == expected_pairs(case)


@pytest.mark.parametrize('name', list(NON_PK) + list(OVERLAP))
def test_s5_models_configure(name, engine):
    case = {**NON_PK, **OVERLAP}[name]
    code = DeclarativeGenerator(items_metadata(case), engine, []).generate()
    assert mapped_pairs(load_class(code)) == expected_pairs(case)


def test_s5_rows_in_both_directions(engine):
    metadata = items_metadata(NON_PK['composite'])
    code = DeclarativeGenerator(metadata, engine, []).generate()
    items = load_class(code)
    keys = {rel.direction.name: rel.key for rel in sa_inspect(items).relationships}
    up, down = keys['MANYTOONE'], keys['ONETOMANY']

    items.metadata.create_all(engine)
    with Session(engine) as session:
        parent = items(id=10, scheme='s', code='p')
        other = items(id=11, scheme='s', code='q')
        child = items(id=20, scheme='t', code='c')
        setattr(child, up, parent)
        session.add_all([parent, other, child])
        session.commit()

    with Session(engine) as session:
        child = session.get(items, 20)
        assert (child.parent_scheme, child.parent_code) == ('s', 'p')
        assert getattr(child, up).id == 10
        assert [row.id for row in getattr(session.get(items, 10), down)] == [20]
        assert list(getattr(session.get(items, 11), down)) == []


@pytest.mark.parametrize('name', list(TO_PK))
def test_s6_pk_target_unchanged(name, engine):
    case = TO_PK[name]
    code = check_text(case, engine)
    assert mapped_pairs(load_class(code)) == expected_pairs(case)


def test_s6_other_table_has_no_remote_side(engine):
    metadata = MetaData()
    add_table(metadata, 'owners', ['id', 'scheme', 'code'], ['id'], [['scheme', 'code']])
    add_table(
        metadata,
        'things',
        ['id', 'owner_scheme', 'owner_code'],
        ['id'],
        fks=[(['owner_scheme', 'owner_code'], 'owners', ['scheme', 'code'])],
    )
    code = DeclarativeGenerator(metadata, engine, []).generate()
    assert remote_sides(code, 'Things') == [None]
    assert remote_sides(code, 'Owners') == [None]


def test_s6_selfref_many_to_many_has_no_remote_side(engine):
    metadata = MetaData()
    add_table(metadata, 'items', ['id', 'name'], ['id'])
    add_table(
        metadata,
        'item_links',
        ['left_id', 'right_id'],
        ['left_id', 'right_id'],
        fks=[(['left_id'], 'items', ['id']), (['right_id'], 'items', ['id'])],
    )
    code = DeclarativeGenerator(metadata, engine, []).generate()
    assert remote_sides(code) == [None, None]
