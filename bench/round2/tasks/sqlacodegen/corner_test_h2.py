import re
from collections import Counter

from sqlalchemy import (
    INTEGER,
    VARCHAR,
    Column,
    ForeignKeyConstraint,
    MetaData,
    Table,
    create_engine,
)

from sqlacodegen.generators import DeclarativeGenerator


def test_s1_target_without_declared_unique():
    metadata = MetaData()
    Table(
        'simple_items',
        metadata,
        Column('id', INTEGER, primary_key=True),
        Column('scheme', VARCHAR, nullable=False),
        Column('code', VARCHAR, nullable=False),
        Column('parent_scheme', VARCHAR),
        Column('parent_code', VARCHAR),
        ForeignKeyConstraint(
            ['parent_scheme', 'parent_code'],
            ['simple_items.scheme', 'simple_items.code'],
        ),
    )
    code = DeclarativeGenerator(metadata, create_engine('sqlite://'), []).generate()
    found = Counter(
        frozenset(p.strip().strip('\'"') for p in m.split(',') if p.strip())
        for m in re.findall(r'remote_side\s*=\s*\[([^\]]*)\]', code)
    )
    assert found == Counter(
        [
            frozenset({'scheme', 'code'}),
            frozenset({'parent_scheme', 'parent_code'}),
        ]
    )
