# Annotations are broken when the test file path contains characters like `,` or `:`

I use this plugin in a GitHub Actions workflow. Some of our test files and directories are generated and have unusual names. When a test in one of them fails, or emits a warning, the annotation is attached to the wrong file or does not show up properly.

Example, with `tests/test_sum,fast.py`:

```python
def test_it():
    raise ValueError("ratio: 1, 2")
```

Running `pytest` with `GITHUB_ACTIONS=true` prints this to stderr:

```
::error file=tests/test_sum,fast.py,line=2::test_it%0A%0AValueError: ratio: 1, 2
```

GitHub reads the file as `tests/test_sum`. I expected:

```
::error file=tests/test_sum%2Cfast.py,line=2::test_it%0A%0AValueError: ratio: 1, 2
```

## Expected behaviour

In every annotation the plugin prints, error or warning, the `file` value should be the path the plugin reports today, encoded the way GitHub expects for property values: `%` as `%25`, carriage return as `%0D`, line feed as `%0A`, `:` as `%3A` and `,` as `%2C`. This applies to each such character anywhere in the reported path, including parts that come from `GITHUB_WORKSPACE` or `PYTEST_RUN_PATH` handling. Decoding the value once must give back exactly the original path, so a file whose name literally contains `%2C` has to survive as well.

No other character in the path should change, and paths without any of these five characters should be printed exactly as they are now. The punctuation that belongs to the command itself (`::`, and the `,` and `=` around `file` and `line`) stays literal.

The message after the second `::` is already fine and should stay as it is: only `%`, carriage return and line feed are encoded there, while `:` and `,` remain readable.
