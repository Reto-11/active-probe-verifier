# `merge_nested` reports a cycle for a `skip_if_set` template that is not going to be used

With `merge_nested = true`, a `skip_if_set` entry whose variable already has a value can still make the whole run fail because of what its unused template refers to.

```toml
# pyproject.toml
[tool.pytest_env]
merge_nested = true
SHARED_MODE = { value = "{STORAGE_MODE}", transform = true, skip_if_set = true }

# packages/storage/pyproject.toml
[tool.pytest_env]
STORAGE_MODE = { value = "{SHARED_MODE}", transform = true }
```

`SHARED_MODE=integration pytest packages/storage` stops with a usage error about templates referring to each other in a cycle. `SHARED_MODE` keeps its shell value here, so its template is never expanded and there is no cycle. I expect both variables to be `integration`. The same thing happens when `SHARED_MODE` comes from an env file.

## Expected behaviour

Under `merge_nested`, a `skip_if_set` entry whose variable is already set when the table entries are applied keeps its existing value, and nothing its template refers to may affect the order of the entries or count towards a cycle. Set means set by the shell or by any env file that was loaded, whether through `env_files` in any of the merged tables or through `--envfile`. An empty string is a value too. This holds whichever merged tables the entries are in, and however many entries are involved.

Every template that is expanded must still see the final values of the variables it names, regardless of the table or position in which they are defined.

Everything else should stay as it is:

- A `skip_if_set` template whose variable is not set is expanded, so its references still count.
- An entry without `skip_if_set` overwrites an existing value, so its references count even if the variable is already set.
- A real cycle among templates that would be expanded is still a usage error, also when other entries are skipped. A template naming its own variable is still not a cycle.
- `--pytest-env-verbose` still lists the skipped entry as `SKIP` with the value it kept.
- Without `merge_nested`, entries are still applied in the order they are written.
