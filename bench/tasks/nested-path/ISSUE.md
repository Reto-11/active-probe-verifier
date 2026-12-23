# Wrong key updated when a name repeats in the key path

`bumpversion.utils.set_nested_value(d, value, path)` sets a nested value by a
dotted path. When the last name of the path also appears earlier in it, the
wrong key is written. With

    d = {"tool": {"docs": {"version": {"version": "1.0"}}}}
    set_nested_value(d, "2.0", "tool.docs.version.version")

the table `tool.docs.version` is replaced by the string `"2.0"`. Only the value
at the full path should change: `tool.docs.version.version`.

Paths can repeat a name anywhere. A missing name on the way is still a
`KeyError`, a name on the way that is not a table is still a `ValueError`, and
after such an error the dictionary is unchanged.
