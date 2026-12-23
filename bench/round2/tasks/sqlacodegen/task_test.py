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

from sqlacodegen.generators import DeclarativeGenerator


def test_selfref_composite_unique_target():
    metadata = MetaData()
    Table(
        'simple_items',
        metadata,
        Column('id', INTEGER, primary_key=True),
        Column('scheme', VARCHAR, nullable=False),
        Column('code', VARCHAR, nullable=False),
        Column('parent_scheme', VARCHAR),
        Column('parent_code', VARCHAR),
        UniqueConstraint('scheme', 'code'),
        ForeignKeyConstraint(
            ['parent_scheme', 'parent_code'],
            ['simple_items.scheme', 'simple_items.code'],
        ),
    )
    code = DeclarativeGenerator(metadata, create_engine('sqlite://'), []).generate()
    assert 'remote_side=[scheme, code]' in code
    assert 'remote_side=[id]' not in code
