# as_optional_path() turns an empty setting into the config directory

`view.as_optional_path()` is for settings that may be left out. In YAML people
write an empty string for that:

    log_file: ""

`config["log_file"].as_optional_path()` then returns the current directory or
the configuration directory instead of `None`.

An empty string should give `None`, like a null or missing value. Real paths
work as before, and a value of the wrong type (a number, a list, `false`) is
still a `ConfigTypeError`. An empty string in a source with higher priority
hides a path in a lower one. Only `as_optional_path()` changes: `as_path()`,
`as_filename()` and the `Path`, `Filename` and `Optional` templates keep their
present behaviour.
