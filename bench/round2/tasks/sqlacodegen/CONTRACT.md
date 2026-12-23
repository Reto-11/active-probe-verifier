# Contract: sqlacodegen

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. For a self-referential foreign key to non-primary-key columns, single or composite, the relationship to the referenced row has a remote_side of exactly the referenced columns.
- S2. The same holds when the referenced columns overlap the primary key: primary key plus other columns, part of a composite primary key plus other columns, or only a part of a composite primary key.
- S3. When a table has several foreign keys to itself, each relationship's remote_side follows its own foreign key.
- S4. The rule holds for the declarative, dataclasses and SQLModel generators, with and without nobidi, for tables in a named schema, for reflected metadata, and with columns referred to by their class attribute names.
- S5. Declarative models generated for such tables configure without errors, and the relationships lead to the right rows in both directions, the reverse one keeping the foreign key's own columns as remote_side.
- S6. Self-referential foreign keys to the whole primary key keep the primary key columns as remote_side, and relationships to other tables and many-to-many relationships still have no remote_side.

Left open (no label may depend on these):
- O1. The order of the columns inside remote_side.
- O2. The names given to the generated relationships.
- O3. Whether generated SQLModel code for self-referential tables can be executed and configured as it is.
- O4. How self-referential one-to-one relationships, where the foreign key's own columns are unique, are named and rendered apart from remote_side.
