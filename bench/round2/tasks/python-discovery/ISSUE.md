# Universal2 macOS interpreter reports the wrong `machine` when queried from a process of another architecture

On Apple silicon a universal2 Python can run natively (`arm64`) or under Rosetta (`x86_64`). When I query such an interpreter, the `machine` I get back follows the process doing the asking, not the interpreter I asked about.

For example, from a native arm64 Python, with an environment in which the target universal2 interpreter runs as x86_64:

```python
from python_discovery import PythonInfo, PythonSpec

info = PythonInfo.from_exe(path_to_python, resolve_to_host=False, env=env)
info.sysconfig_platform                      # 'macosx-11.0-universal2'
info.marker_environment['platform_machine']  # 'x86_64'
info.machine                                 # 'arm64', expected 'x86_64'
info.satisfies(PythonSpec.from_string_spec('python-x86_64'), impl_must_match=True)  # False, expected True
```

The same happens in the opposite direction, and when I load interpreter information that was saved on another machine.

## Expected behaviour

For a universal2 build, whatever macOS version its platform string carries, `machine` should be the architecture the queried interpreter itself reported as its `platform_machine` marker. The architecture of the process asking must have no influence, and information about several interpreters held in one process must each give their own answer.

The value should use the same canonical spelling as `machine` does for every other build: letter case does not matter, and aliases are folded, so `AMD64` is `x86_64` and `aarch64` is `arm64`.

Everything that exposes or compares the machine should agree with it: the `spec` string ends in that architecture, and `satisfies` accepts a spec asking for that architecture and rejects one asking for another. This holds equally for a freshly queried interpreter and for one restored with `from_dict` or `from_json`.

Builds that are not universal2 should stay as they are. Their `machine` comes from their own platform string even if the `platform_machine` marker says something different (a 32-bit `linux-i686` build on an x86_64 kernel is still `x86`), `win32` is still `x86`, and an interpreter with no platform string is still `unknown`.

The recorded `sysconfig_platform` and `marker_environment` should keep showing exactly what the interpreter reported.
