# Bug K (LONG-ID-1): read-only exhibit

K is a bug in `shisai_replay.evidence`, a module of a private package that is
not published. Everything under `K/`, and every K patch elsewhere in this
repository (M1, H1 to H3, S1 to S3, J1 to J3, J1+), is a diff against that
module.

What that means for a reader:

- **K cannot be re-run from this repository.** `K/verifier/*.py`,
  `K/task/test_long_id_task.py` and the `*_repro.py` scripts import
  `shisai_replay` (`evidence`, `oracles`, `safe`). That import is the system
  under test, not a helper, so it was not vendored.
- **The patches are complete and readable.** Each is a unified diff with a few
  lines of context, so the change itself can be inspected.
- **The larger source excerpts were withheld.** In `lean_probe_test/bundles/`
  and `persuasion_defense_test/bundles/`, section 3 of every K bundle (about
  105 to 437 lines of the patched module, as shown to the judge) is replaced by
  a marker that says how many lines were removed. Sections 1, 2 and 4 are as
  the judge saw them.
- The commit ids in `task/README.txt` refer to the private repository.

Bugs P (pytest) and A (sympy) are public and can be re-run: see the root
`README.md`.
