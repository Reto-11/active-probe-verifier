# `--regression-artifacts` loses earlier indexes, and `--regen-from` misses indexes in subfolders

I collect failed checks with `--regression-artifacts=DIR` and accept them later with `--regen-from`. I run without xdist here, but some of the folders I collect hold `index-gw0.json`-style files from CI jobs that used it.

Two things go wrong:

```console
$ pytest --regression-artifacts=artifacts test_foo.py::test_changed   # fails, artifacts saved
$ pytest --regression-artifacts=artifacts test_foo.py::test_ok        # passes
$ pytest --regen-from=artifacts                                       # usage error: no index found

$ pytest --regression-artifacts=all/linux/run1 test_foo.py::test_changed
$ pytest --regen-from=all                                             # usage error: no index found
```

The second session failed nothing, yet it removed the index of the first. In the other case the index is there, just not at the top of what I passed. Zips have the same problem, except when everything sits in one top-level folder.

## Expected when saving

- Only a failed regression check may change the artifacts directory. A session without one, whatever else happens in it, neither creates the directory nor changes or removes anything already there.
- A session that does save artifacts leaves all indexes with other names than its own as they were, so they can still be applied. A later failing session may still replace the index that has the same name as its own; I am not asking to change that.
- The closing `regression artifacts saved in: ...` line is shown when the session itself saved artifacts, even if it saved the same failure as an earlier session, and is not shown because of what earlier sessions left.

## Expected when applying

- `--regen-from` applies every `index-*.json` index in the source, at whatever depth and however many there are, whether the source is a directory or a zip. Finding one index never hides another. The files an index lists are relative to the folder that index is in. Other, unrelated files in the source are ignored.
- The saved copies of references, which are kept in `expected` and `obtained` folders, are not indexes even if a reference happens to be called something like `index-v2.json`. Such a reference is updated like any other.
- The existing safeguards hold for all the indexes found, taken together. It is still a usage error, with no reference modified, if the source has no index at all, if any index is invalid, or if an index lists a file outside the source. If indexes disagree on the obtained contents of a reference, that reference is skipped, the others are still updated, and the exit code is non-zero.

The names and format of the saved files should stay as they are.
