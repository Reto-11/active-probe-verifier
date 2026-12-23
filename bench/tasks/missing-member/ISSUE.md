# Looking up a missing member adds it to a defaultdict

`resolve_pointer(doc, pointer, default)` changes the document when it is a
`collections.defaultdict`:

    doc = defaultdict(dict)
    resolve_pointer(doc, "/missing", None)   # returns {} instead of None
    dict(doc)                                # {'missing': {}}

A lookup must never change the document. A member that is not in a mapping is
missing: the default is returned, or `JsonPointerException` is raised when no
default is given, whatever the mapping does for missing keys (`__missing__`).
Members that are present resolve as before, whatever their value, and objects
that are not mappings but support `[...]` still work.
