import re

from sqlalchemy import (
    INTEGER,
    VARCHAR,
    Column,
    ForeignKeyConstraint,
    Index,
    MetaData,
    Table,
    create_engine,
)

from sqlacodegen.generators import DeclarativeGenerator


def test_s1_unique_index_target():
    metadata = MetaData()
    Table(
        'simple_items',
        metadata,
        Column('id', INTEGER, primary_key=True),
        Column('scheme', VARCHAR, nullable=False),
        Column('code', VARCHAR, nullable=False),
        Column('parent_scheme', VARCHAR),
        Column('parent_code', VARCHAR),
        Index('ix_scheme_code', 'scheme', 'code', unique=True),
        ForeignKeyConstraint(
            ['parent_scheme', 'parent_code'],
            ['simple_items.scheme', 'simple_items.code'],
        ),
    )
    code = DeclarativeGenerator(metadata, create_engine('sqlite://'), []).generate()
    found = [
        frozenset(p.strip().strip('\'"') for p in m.split(',') if p.strip())
        for m in re.findall(r'remote_side\s*=\s*\[([^\]]*)\]', code)
    ]
    assert frozenset({'scheme', 'code'}) in found
    assert frozenset({'id'}) not in found
