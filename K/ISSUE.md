# One test with a very long name makes the whole run's evidence absent

Found on the first run of the labels door on a public project the engine had
not seen. Four small test commands gave rows as usual. Every run of the
project's whole suite had `evidence.source: absent`, with the reason

    evidence report line 2173 is not an item report

(the line number differs by commit).

Reproduced outside the check with the engine's own recorder: that line is an
ordinary item report. Its `nodeid` is

    ...::test_large_text_is_packed[A detailed clinical report with caf\xe9 notes. ...

and is longer than 4,096 characters: the test is parametrized with a
13,200-character text, and pytest uses the text as the test's id.

What happens:

- A run in which 1,655 tests passed, exit code 0, is NOT CHECKED ("no result
  that says the tests pass or fail").
- A failing run is FAIL from the runner's printed line alone: it names no
  failing test.

What should happen: a test with a long name is a test like any other. The run
keeps its evidence, the test is counted with its outcome, a failing one is
named, and two different tests are never taken for one.

The reader is `shisai_replay/evidence.py` (`from_pytest_reports`).
