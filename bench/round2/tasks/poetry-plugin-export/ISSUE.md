# pylock.toml export loses wheels when the sdist is listed between them

Exporting to `pylock.toml` can silently leave out some of a package's wheels. It depends on the order in which the package's files are listed in `poetry.lock`.

For example, `poetry.lock` contains this package (the wheels' names are normalized differently, so the sdist ends up between them):

```toml
[[package]]
name = "foo.bar"
version = "1.0"
files = [
    {file = "foo.bar-1.0-py2-none-any.whl", hash = "sha256:aaaa"},
    {file = "foo.bar-1.0.tar.gz", hash = "sha256:bbbb"},
    {file = "foo_bar-1.0-py3-none-any.whl", hash = "sha256:cccc"},
]
```

After `poetry export -f pylock.toml -o pylock.toml`, the package has its `sdist`, but `wheels` contains only `foo_bar-1.0-py3-none-any.whl`. The py2 wheel is gone, and there is no warning.

## Expected behaviour

For a package that comes from a package index (PyPI or any other configured source), the export must not depend on where the sdist sits among the locked files:

- `wheels` contains every locked wheel exactly once, in the same relative order as in `poetry.lock`.
- `sdist` contains the package's source distribution (`.tar.gz` or `.zip`), which never shows up in `wheels`.
- Every entry carries the data of its own file: name, URL and hash, plus size and upload time where the index provides them.

This holds for each package in the lock file, however many wheels it has.

Everything that works today should stay as it is. Packages whose wheels are already listed next to each other export the same data as before. A package with only wheels has no `sdist` key, and one with only an sdist has no `wheels` key. Packages locked from a direct URL still get a single `archive` entry, and the `requirements.txt` export still lists the hashes of all files.
