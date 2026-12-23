# Wrong `remote_side` for self-referential foreign keys that don't target the primary key

When a table has a foreign key to itself and that key points at a unique constraint instead of the primary key, the generated relationship has the wrong `remote_side`. The generated models can't be used: SQLAlchemy raises an `ArgumentError` as soon as the mappers are configured.

```sql
CREATE TABLE simple_items (
    id INTEGER PRIMARY KEY,
    scheme VARCHAR NOT NULL,
    code VARCHAR NOT NULL,
    parent_scheme VARCHAR,
    parent_code VARCHAR,
    UNIQUE (scheme, code),
    FOREIGN KEY (parent_scheme, parent_code) REFERENCES simple_items (scheme, code)
);
```

The declarative generator gives the parent relationship `remote_side=[id]`, although `id` plays no part in this foreign key. I expected `remote_side=[scheme, code]`.

## Expected behaviour

For every self-referential foreign key, the `remote_side` of the relationship pointing to the referenced row should list exactly the columns that this foreign key references: all of them, and no others. This is decided by the foreign key alone. It does not matter how many columns it has, or whether the referenced columns are outside the primary key, share some columns with it, or are only a part of it. If a table has several foreign keys to itself, each relationship follows its own foreign key.

As in the rest of the generated class, columns are referred to by their attribute names, so a column called `class` appears as `class_`.

This applies to every generator that writes relationships (declarative, dataclasses, SQLModel), with or without the `nobidi` option, for tables in a named schema, and for both reflected and hand-built metadata. For the declarative generator, the resulting models should configure without errors, and following the relationships in either direction should give the right rows.

## What should stay the same

- The reverse relationship (from the referenced row to the rows pointing at it) keeps the foreign key's own columns as its `remote_side`.
- Self-referential foreign keys that target the whole primary key, single-column or composite, still have the primary key columns as `remote_side`.
- Relationships to other tables, and many-to-many relationships through an association table (including self-referential ones), still have no `remote_side`.
