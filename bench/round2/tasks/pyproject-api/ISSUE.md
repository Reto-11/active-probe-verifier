# In-tree backend cannot be imported when its path contains the path-list separator

I keep my build backend inside the project and point to it with `backend-path`. If the directory name contains the character the platform uses to separate entries in path lists (`os.pathsep`, so `:` on Linux and macOS, `;` on Windows), `SubprocessFrontend` cannot load the backend, although the directory exists and the name is legal.

```toml
[build-system]
requires = []
build-backend = "my_backend"
backend-path = ["back:end"]
```

```python
from pathlib import Path
from pyproject_api import SubprocessFrontend

frontend = SubprocessFrontend(*SubprocessFrontend.create_args_from_folder(Path("project"))[:-1])
frontend.get_requires_for_build_wheel()  # fails, my_backend is not found
```

Renaming the directory to `backend` makes it work. I get the same failure with an ordinary `backend-path` when the project itself is checked out below a directory with such a name.

## Expected behaviour

Every backend path stands for exactly one directory, taken literally, whatever separators its full path contains and wherever they are. This holds for every hook and every call, for absolute and relative project folders, and when the paths are passed directly to the `SubprocessFrontend` constructor.

With several backend paths, all of them are importable and are searched in the order listed, ahead of the caller's `PYTHONPATH` and of installed packages.

Nothing else becomes importable because of a backend path. The parts of a name on either side of a separator are not search locations, and the project folder is importable only if it is itself listed.

The rest should stay as it is today:

- `PYTHONPATH` set by the caller is still a normal separated list. Its entries stay importable by the backend, in their order, with or without a `backend-path`.
- Calling the frontend does not change the caller's own `os.environ` or `sys.path`.
- Projects with ordinary directory names, or with no `backend-path` at all, keep working as before.
