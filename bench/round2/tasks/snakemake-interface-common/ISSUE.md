# List-valued plugin settings fail or keep the wrong item types

Plugin settings fields that take several values (`nargs` such as `"+"`) do not work when I read them back with `get_settings`:

```python
@dataclass
class Settings(SettingsBase):
    ports: List[int] = field(
        default_factory=list, metadata={"help": "ports", "nargs": "+"}
    )

# MyPlugin is a PluginBase subclass with cli_prefix "test" and settings_cls Settings
MyPlugin().get_settings(SimpleNamespace(test_ports=["80", "443"]))
```

This raises a `WorkflowError` ("Failed to interpret value ..."). If I annotate the field as `list[int]` instead, there is no error, but I get the strings `["80", "443"]` back. I expect `[80, 443]`.

## Expected behaviour

When a field is typed as a list of `T` and the parsed arguments hold a list, the setting should be a list of the same length and order, in which every item has gone through exactly the treatment that the value of a single-valued field of type `T` gets today. Here `T` is a plain type such as `str`, `int`, `float` or `Path`. The spelling `List[T]` or `list[T]` makes no difference, nor does wrapping either one in `Optional[...]`. The number of items does not matter either: one item gives a list of one, and an empty list stays empty.

Field metadata may also carry an explicit `"type"`. As with single-valued fields, it takes precedence over the annotation; if the parsed value is a list, a plain type given there describes the individual items.

An item that cannot be converted should be reported as a `WorkflowError`, as an invalid single value is.

Everything else should stay as it is: single-valued fields (including `Optional` ones), fields annotated as bare `list`, which keep their items untouched, and fields with a `parse_func`, which is still called once with the whole parsed value and whose result is used. An argument that is `None` still leaves the field at its default, and `typing.Union` of several real types is still rejected with `InvalidPluginException`.
